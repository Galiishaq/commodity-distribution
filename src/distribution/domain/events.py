from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID


@dataclass
class OperatorRegistered:
    operator_id: UUID
    email: str
