from pydantic import BaseModel
from uuid import UUID


class TransaoConta(BaseModel):

    transacao_id: UUID
    conta_id: UUID
