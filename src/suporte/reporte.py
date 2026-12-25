from pydantic import BaseModel, Field

# Teto do campo da captura em caracteres de base64. Existe para o corpo ser
# recusado na validação, e não depois de a aplicação já ter montado um
# objeto gigante — o tamanho real, em bytes, é conferido de novo ao
# decodificar (ver src/service/reportes.py).
MAX_TELA_BASE64 = 8_000_000


class ReporteCreate(BaseModel):
    """O que a tela de reporte envia.

    `url` e `navegador` vêm do cliente porque só ele sabe onde a pessoa
    estava: o Referer é opcional e o servidor não enxerga a rota do SPA,
    que vive depois do `#`/no history do navegador.
    """

    titulo: str = Field(min_length=3, max_length=120)
    descricao: str = Field(min_length=3, max_length=4000)
    esperado: str = Field(default="", max_length=2000)
    url: str = Field(default="", max_length=500)
    navegador: str = Field(default="", max_length=400)
    # PNG em base64, com ou sem o prefixo `data:image/png;base64,`.
    tela: str | None = Field(default=None, max_length=MAX_TELA_BASE64)


class ReporteRecebido(BaseModel):
    protocolo: str
    com_tela: bool
