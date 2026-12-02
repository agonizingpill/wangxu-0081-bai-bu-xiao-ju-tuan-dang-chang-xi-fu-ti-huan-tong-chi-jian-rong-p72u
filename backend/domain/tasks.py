"""Score spare wardrobes on the worker."""
from core.errors import DomainError
from domain.candidate_rack import rank


def run(conn,kind,payload):
    if kind=="rank_cast_alternative":
        return rank(conn,payload["code"],payload.get("batch"))
    raise DomainError(422,"Unknown wardrobe match task")
