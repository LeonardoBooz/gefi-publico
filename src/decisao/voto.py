from pydantic import BaseModel
from uuid import UUID


class Voto(BaseModel):

    membro: UUID
    decisao: UUID
    voto: int
