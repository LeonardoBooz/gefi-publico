from pydantic import BaseModel
from uuid import UUID


class DecisaoConta(BaseModel):

    decisao_id: UUID
    conta_id: UUID
