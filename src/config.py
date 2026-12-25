import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

POSTGRES_USER = os.getenv("POSTGRES_USER", "gefi")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "gefi")
POSTGRES_DB = os.getenv("POSTGRES_DB", "gefi")
POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
POSTGRES_PORT = os.getenv("POSTGRES_PORT", "5432")

DATABASE_URL = (
    f"postgresql+psycopg://{POSTGRES_USER}:{POSTGRES_PASSWORD}"
    f"@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}"
)

# Inatividade: a sessão morre sozinha se ficar este tempo parada. O prazo
# desliza a cada requisição autenticada (ver ServiceSessoes.resolver).
SESSAO_DURACAO_MINUTOS = int(os.getenv("SESSAO_DURACAO_MINUTOS", "30"))

# Teto absoluto: nem deslizando sucessivamente a sessão passa disso.
SESSAO_VIDA_MAXIMA_HORAS = int(os.getenv("SESSAO_VIDA_MAXIMA_HORAS", "12"))

# Quantas sessões vivas um usuário pode ter ao mesmo tempo. Ao passar do
# teto, a mais antiga é revogada — celular, trabalho e casa cabem, mas a
# lista não cresce sem fim com sessões esquecidas.
MAX_SESSOES_POR_USUARIO = int(os.getenv("MAX_SESSOES_POR_USUARIO", "10"))

BCRYPT_ROUNDS = int(os.getenv("BCRYPT_ROUNDS", "12"))

# --- cookie de sessão (RFC 6265) -----------------------------------------
# Em produção isto é sempre 1. Com 0, o cookie sai sem `Secure` e sem o
# prefixo `__Host-` (que o navegador recusaria sem `Secure`), que é o único
# jeito de a sessão funcionar em http://localhost e nos testes.
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "1").strip().lower() in (
    "1",
    "true",
    "sim",
)

# `__Host-` exige Secure + Path=/ + ausência de Domain, e o navegador recusa
# o cookie se faltar qualquer um. É o que impede um subdomínio de sobrescrever
# a sessão (RFC 6265 §8.6 descreve a fraqueza; o prefixo está no 6265bis).
_PREFIXO_COOKIE = "__Host-" if COOKIE_SECURE else ""
COOKIE_SESSAO = f"{_PREFIXO_COOKIE}gefi_sessao"
COOKIE_CSRF = f"{_PREFIXO_COOKIE}gefi_csrf"

# Lax e não Strict: com Strict, quem clica no link de confirmação vindo do
# e-mail chega deslogado, porque o cookie não acompanha navegação de outro
# site. Atributo definido no draft-ietf-httpbis-rfc6265bis, não na RFC 6265.
COOKIE_SAMESITE = os.getenv("COOKIE_SAMESITE", "lax")

# Origens aceitas nas requisições que mudam estado. Vazio = só checa o token
# CSRF (o cabeçalho Origin nem sempre existe: RFC 6454 não o exige de todo
# cliente, e cliente que não é navegador costuma omiti-lo).
ORIGENS_PERMITIDAS = tuple(
    origem.strip()
    for origem in os.getenv("ORIGENS_PERMITIDAS", "").split(",")
    if origem.strip()
)

# --- força bruta ----------------------------------------------------------
# Erros seguidos antes da PRIMEIRA trava temporária. O contador zera a cada
# login bem-sucedido.
MAX_TENTATIVAS_LOGIN = int(os.getenv("MAX_TENTATIVAS_LOGIN", "5"))

# A trava temporária dobra a cada novo erro, a partir da base e até o teto.
# Ela se solta sozinha: o dono da conta não precisa do e-mail para voltar.
BLOQUEIO_TEMPORARIO_BASE_SEG = int(
    os.getenv("BLOQUEIO_TEMPORARIO_BASE_SEG", "60")
)
BLOQUEIO_TEMPORARIO_MAX_SEG = int(
    os.getenv("BLOQUEIO_TEMPORARIO_MAX_SEG", "900")
)

# Só depois de insistir MUITO a conta trava de vez e passa a exigir o link
# de redefinição. Alto de propósito: bloqueio permanente barato vira arma de
# negação de serviço contra quem só sabe o seu e-mail.
MAX_TENTATIVAS_BLOQUEIO = int(os.getenv("MAX_TENTATIVAS_BLOQUEIO", "10"))

# --- limite de requisições (429, RFC 6585 §4) -----------------------------
# Pares "tentativas/janela em segundos". O limite por IP depende de o IP
# chegar correto: atrás de proxy reverso, suba o uvicorn com
# --proxy-headers --forwarded-allow-ips=<ip do proxy>, senão qualquer um
# forja o X-Forwarded-For e passa por baixo do limite.
LIMITE_LOGIN_IP = (int(os.getenv("LIMITE_LOGIN_IP", "20")), 900)
LIMITE_LOGIN_CONTA = (int(os.getenv("LIMITE_LOGIN_CONTA", "5")), 900)
LIMITE_EMAIL_IP = (int(os.getenv("LIMITE_EMAIL_IP", "5")), 3600)
# API para empresas (src/api): chamadas por chave, por minuto.
LIMITE_API_CHAVE = (int(os.getenv("LIMITE_API_CHAVE", "120")), 60)
LIMITE_EMAIL_CONTA = (int(os.getenv("LIMITE_EMAIL_CONTA", "3")), 3600)
LIMITE_CADASTRO_IP = (int(os.getenv("LIMITE_CADASTRO_IP", "10")), 3600)
# Aberturas do link de convite contadas por IP e hora (a contagem já é uma por endereço).
LIMITE_VISITA_CONVITE_IP = (int(os.getenv("LIMITE_VISITA_CONVITE_IP", "30")), 3600)

# Buscas de pessoa por apelido/e-mail, por usuário. A busca é exata e não
# lista ninguém, mas ainda responde "existe" ou "não existe" — em volume,
# isso vira teste de dicionário. O teto transforma um varredor em alguém
# que leva anos para varrer.
LIMITE_BUSCA_USUARIO = (int(os.getenv("LIMITE_BUSCA_USUARIO", "60")), 3600)

# Interruptor geral, para os testes que não estão medindo limite.
LIMITES_HABILITADOS = os.getenv(
    "LIMITES_HABILITADOS", "1"
).strip().lower() in ("1", "true", "sim")

# Login com Google (OpenID Connect). Sem client id configurado, o endpoint
# /auth/google responde 503 em vez de aceitar token sem validar audience.
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID") or None
GOOGLE_TOLERANCIA_RELOGIO_SEG = int(os.getenv("GOOGLE_TOLERANCIA_RELOGIO_SEG", "10"))

# Confirmação de e-mail: exigida de todo mundo, inclusive de quem entra
# pelo Google. O token viaja no link enviado por e-mail.
CONFIRMACAO_EMAIL_VALIDADE_HORAS = int(
    os.getenv("CONFIRMACAO_EMAIL_VALIDADE_HORAS", "24")
)

# Redefinição de senha vence bem antes da confirmação: 24h é tolerável para
# um "confirme seu endereço", mas é uma janela longa demais para uma chave
# que troca a senha de quem a apresentar.
REDEFINICAO_VALIDADE_HORAS = int(os.getenv("REDEFINICAO_VALIDADE_HORAS", "1"))
APP_BASE_URL = os.getenv("APP_BASE_URL", "http://localhost:8000")
# Endereço público da API, para links que outro serviço busca sozinho (a
# agenda .ics que o Google Agenda assina). Em produção o nginx serve a API
# em /api no mesmo domínio do app.
API_PUBLICA_URL = os.getenv("API_PUBLICA_URL", APP_BASE_URL.rstrip("/") + "/api")

# Expurgo de tokens. A regra vive no banco (limpar_tokens_expirados); estes
# valores dizem só quanto tempo guardar e de quanto em quanto disparar.
TOKENS_RETENCAO_DIAS = int(os.getenv("TOKENS_RETENCAO_DIAS", "1"))
LIMPEZA_INTERVALO_MINUTOS = int(os.getenv("LIMPEZA_INTERVALO_MINUTOS", "60"))

# Envio de e-mail. Com SMTP_HOST definido, envia de verdade; sem ele, cai
# no log e no arquivo. Um seletor a menos: a presença do host é o próprio
# interruptor.
SMTP_HOST = os.getenv("SMTP_HOST") or None
SMTP_PORTA = int(os.getenv("SMTP_PORTA", "1025"))
SMTP_USUARIO = os.getenv("SMTP_USUARIO") or None
SMTP_SENHA = os.getenv("SMTP_SENHA") or None
SMTP_TLS = os.getenv("SMTP_TLS", "0").strip().lower() in ("1", "true", "sim")
EMAIL_REMETENTE = os.getenv("EMAIL_REMETENTE", "GEFI <nao-responda@gefi.dev>")

# Cópia local de tudo que sai, para o dev acompanhar com `tail -f`.
EMAIL_ARQUIVO = os.getenv("EMAIL_ARQUIVO", "var/emails.log")

# --- foto de perfil -------------------------------------------------------
FOTOS_DIRETORIO = os.getenv("FOTOS_DIRETORIO", "var/fotos")

# 512 KB. O navegador reduz para 256x256 antes de enviar, então uma imagem
# legítima fica muito abaixo disso; o teto existe para o caso de alguém
# mandar o original de 12 MP direto na API.
FOTO_MAX_BYTES = int(os.getenv("FOTO_MAX_BYTES", str(512 * 1024)))

# Anexos de decisões e projetos (ver src/anexos/). As imagens chegam já
# reduzidas pelo navegador; o teto barra o original de quem contornar isso.
ANEXOS_DIRETORIO = os.getenv("ANEXOS_DIRETORIO", "var/anexos")
# Web Push (notificações no aparelho). Par VAPID em base64url: gere com
# `python -m src.notificacao.push`. Sem as chaves, o push fica desligado e
# o sino e o e-mail seguem funcionando.
VAPID_PUBLICA = os.getenv("VAPID_PUBLICA", "")
VAPID_PRIVADA = os.getenv("VAPID_PRIVADA", "")
# Quem os serviços de push contatam se algo der errado (RFC 8292).
VAPID_CONTATO = os.getenv("VAPID_CONTATO", "mailto:contato@gefi.dev")
# Testes desligam: e-mail e push saem na mesma thread, para conferir.
NOTIFICACOES_EM_SEGUNDO_PLANO = os.getenv("NOTIFICACOES_EM_SEGUNDO_PLANO", "1") == "1"

ANEXO_MAX_BYTES = int(os.getenv("ANEXO_MAX_BYTES", str(2 * 1024 * 1024)))
# PDF não passa pela redução no navegador: nota fiscal escaneada pesa mais.
ANEXO_DOCUMENTO_MAX_BYTES = int(os.getenv("ANEXO_DOCUMENTO_MAX_BYTES", str(5 * 1024 * 1024)))
ANEXOS_POR_ITEM = int(os.getenv("ANEXOS_POR_ITEM", "20"))

# Apoio financeiro (ver src/apoio/). Sem token, a opção não aparece.
MERCADOPAGO_ACCESS_TOKEN = os.getenv("MERCADOPAGO_ACCESS_TOKEN", "")
# "Assinatura secreta" dos webhooks, no painel do Mercado Pago. Opcional:
# o estado é sempre relido na API, mas com ela o aviso falso nem chega lá.
MERCADOPAGO_WEBHOOK_SECRET = os.getenv("MERCADOPAGO_WEBHOOK_SECRET", "")
APOIO_MINIMO = int(os.getenv("APOIO_MINIMO", "1"))
APOIO_MAXIMO = int(os.getenv("APOIO_MAXIMO", "5000"))
APOIO_EXPIRA_MINUTOS = int(os.getenv("APOIO_EXPIRA_MINUTOS", "30"))
LIMITE_APOIO_USUARIO = (int(os.getenv("LIMITE_APOIO_USUARIO", "10")), 3600)
LIMITE_AVISO_PAGAMENTO_IP = (int(os.getenv("LIMITE_AVISO_PAGAMENTO_IP", "600")), 3600)


# --- reporte de problema --------------------------------------------------
# Onde caem os relatos enviados pelo botão do rodapé. Arquivo local por ora:
# não há emissor de chamado, e um diretório que se lê com `ls` já serve.
REPORTES_DIRETORIO = os.getenv("REPORTES_DIRETORIO", "var/reportes")

# Teto da captura de tela, em bytes, já decodificada. Um PNG de tela cheia
# fica na casa de 1 MB; o dobro disso é folga suficiente e evita que um
# relato sozinho encha o disco.
REPORTE_TELA_MAX_BYTES = int(os.getenv("REPORTE_TELA_MAX_BYTES", str(4 * 1024 * 1024)))

# Relatos por hora, por usuário. O botão é aberto a qualquer autenticado e
# grava arquivo em disco — sem teto, um laço de cliente enche o volume.
LIMITE_REPORTE_USUARIO = (int(os.getenv("LIMITE_REPORTE_USUARIO", "20")), 3600)

# Formulário "Entre em contato" da página inicial. Para onde vai a mensagem;
# sem isto o formulário responde 503 em vez de fingir que enviou.
CONTATO_EMAIL = os.getenv("CONTATO_EMAIL") or None

# Mensagens de contato por hora, por IP. É o único POST aberto a quem não
# tem conta, e cada um vira um e-mail na caixa de alguém.
LIMITE_CONTATO_IP = (int(os.getenv("LIMITE_CONTATO_IP", "5")), 3600)

# Sugestões enviadas de dentro da aplicação, com texto e/ou áudio. Ficam em
# disco como os relatos de problema e vão por e-mail para CONTATO_EMAIL.
SUGESTOES_DIRETORIO = os.getenv("SUGESTOES_DIRETORIO", "var/sugestoes")
# Dois minutos de voz em Opus ficam perto de 500 KB; o teto dá folga para o
# AAC do Safari, que comprime menos.
SUGESTAO_AUDIO_MAX_BYTES = int(os.getenv("SUGESTAO_AUDIO_MAX_BYTES", str(2 * 1024 * 1024)))
LIMITE_SUGESTAO_USUARIO = (int(os.getenv("LIMITE_SUGESTAO_USUARIO", "10")), 3600)

# Extratos de exemplo que a pessoa envia, se quiser, para criarmos o leitor
# de um banco que ainda não é suportado. Ficam só em disco (nunca vão por
# e-mail: uma cópia numa caixa de entrada escaparia do prazo) e são
# apagados ao fim da retenção, ou antes, se a própria pessoa pedir.
EXTRATOS_MODELO_DIRETORIO = os.getenv("EXTRATOS_MODELO_DIRETORIO", "var/extratos-modelo")
EXTRATO_MODELO_MAX_BYTES = int(os.getenv("EXTRATO_MODELO_MAX_BYTES", str(2 * 1024 * 1024)))
EXTRATO_MODELO_RETENCAO_DIAS = int(os.getenv("EXTRATO_MODELO_RETENCAO_DIAS", "30"))
LIMITE_EXTRATO_MODELO_USUARIO = (int(os.getenv("LIMITE_EXTRATO_MODELO_USUARIO", "5")), 3600)

# Perguntas ao Gefi por pessoa por hora. Hoje as respostas são baratas
# (regras); o teto existe para quando houver inferência por trás.
LIMITE_PERGUNTA_USUARIO = (int(os.getenv("LIMITE_PERGUNTA_USUARIO", "120")), 3600)

# Exemplos interativos da página inicial: quanto tempo vivem e quantos um
# mesmo IP abre por hora (cada um cria pessoas e caixas no banco).
EXEMPLO_DURACAO_MINUTOS = int(os.getenv("EXEMPLO_DURACAO_MINUTOS", "120"))
LIMITE_EXEMPLO_IP = (int(os.getenv("LIMITE_EXEMPLO_IP", "10")), 3600)

# Respostas por IA (Claude, da Anthropic). Sem chave, o provedor fica
# indisponível e o Gefi responde só com as regras. O SDK lê a chave de
# ANTHROPIC_API_KEY; aqui só se decide se a opção aparece.
IA_HABILITADA = bool(os.getenv("ANTHROPIC_API_KEY"))
# O modelo precisa aceitar mensagem de sistema no meio da conversa (Opus
# 5.5, Sonnet 5.5, Haiku 5.5, Fable): é por ela que vai a data de hoje.
IA_MODELO = os.getenv("IA_MODELO", "claude-opus-5-5")
# low | medium | high | xhigh | max. Conversa curta responde bem em medium.
IA_ESFORCO = os.getenv("IA_ESFORCO", "medium")
# Cada pergunta por IA custa: teto por pessoa por hora.
LIMITE_PERGUNTA_IA_USUARIO = (int(os.getenv("LIMITE_PERGUNTA_IA_USUARIO", "30")), 3600)

# Quem administra a PLATAFORMA (não um caixa): lê relatos, sugestões e
# extratos de exemplo. E-mails separados por vírgula. Por variável de
# ambiente e não por coluna: ninguém se promove pela interface, e o
# servidor de produção decide sem depender do usuário semeado.
ADMINS_PLATAFORMA = frozenset(
    email.strip().lower()
    for email in os.getenv("ADMINS_PLATAFORMA", "").split(",")
    if email.strip()
)
