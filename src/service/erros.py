"""Erros de domínio, traduzidos para HTTP na camada de controller."""


class ErroDeDominio(Exception):
    pass


class NaoEncontradoError(ErroDeDominio):
    """Recurso inexistente -> 404."""


class ConflitoError(ErroDeDominio):
    """Violação de unicidade ou de regra de negócio -> 409."""


class NaoAutenticadoError(ErroDeDominio):
    """Credencial ausente, inválida ou sessão expirada -> 401."""


class ProibidoError(ErroDeDominio):
    """Autenticado, mas sem permissão sobre o recurso -> 403."""


class EmailNaoConfirmadoError(ErroDeDominio):
    """Credencial correta, mas o e-mail ainda não foi confirmado -> 403."""


class ContaBloqueadaError(ErroDeDominio):
    """Bloqueada de vez por insistência em senha errada -> 403.

    Só a redefinição de senha confirmada por e-mail destrava.
    """


class LimiteExcedidoError(ErroDeDominio):
    """Requisições demais em pouco tempo -> 429 (RFC 6585 §4).

    `segundos` vira o cabeçalho Retry-After (RFC 9110 §10.2.3), que diz ao
    cliente quando vale a pena tentar de novo.
    """

    def __init__(self, mensagem: str, segundos: int) -> None:
        super().__init__(mensagem)
        self.segundos = max(1, segundos)


class ContaTravadaError(LimiteExcedidoError):
    """Trava temporária por erros de senha -> 429, com Retry-After.

    Diferente de ContaBloqueadaError: esta se solta sozinha, sem e-mail.
    """


class CsrfInvalidoError(ProibidoError):
    """Requisição por cookie sem prova de origem própria -> 403."""


class SenhaAtualIncorretaError(ProibidoError):
    """Reautenticação falhou na troca de senha -> 403, não 401.

    A distinção importa. 401 significa "esta requisição não tem credencial
    válida" e é o que o cliente lê como "a sessão acabou" — interceptador
    que redireciona para o login em qualquer 401 é dos padrões mais comuns
    de frontend que existem.

    Aqui a sessão está perfeitamente válida: o que falhou foi a prova
    extra pedida no momento em que o privilégio muda. Responder 401
    deslogaria quem apenas errou de tecla, e o motivo levaria horas para
    ser encontrado. 403 com código próprio diz a mesma coisa sem a
    armadilha (RFC 9110 §15.5.4).
    """


class IndisponivelError(ErroDeDominio):
    """Recurso opcional não configurado no servidor -> 503."""
