import datetime

from pydantic import BaseModel


class ResumoPlataforma(BaseModel):
    usuarios: int
    usuarios_confirmados: int
    usuarios_novos_7_dias: int
    caixas: int
    lancamentos: int
    relatos: int
    sugestoes: int
    extratos_modelo: int


class RelatoAdmin(BaseModel):
    protocolo: str
    quando: datetime.datetime
    titulo: str
    descricao: str
    esperado: str
    url: str
    navegador: str
    usuario_email: str
    tem_tela: bool


class SugestaoAdmin(BaseModel):
    protocolo: str
    quando: datetime.datetime
    texto: str
    url: str
    usuario_email: str
    tem_audio: bool
    duracao_segundos: int | None = None


class ExtratoModeloAdmin(BaseModel):
    protocolo: str
    banco: str
    formato: str
    nome_arquivo: str
    observacao: str
    usuario_email: str
    enviado_em: datetime.datetime
    expira_em: datetime.datetime
