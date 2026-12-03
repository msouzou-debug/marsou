from sqlalchemy.orm import Session

from .models import AuditLog, User


def log(db: Session, user: User | None, action: str, entity: str, entity_id=None, detail=None, actor: str | None = None):
    """Every write, sign-in, export and report goes through here."""
    db.add(AuditLog(user_id=user.id if user else None, actor=actor or (user.name if user else "system"),
                    action=action, entity=entity, entity_id=str(entity_id) if entity_id is not None else None, detail=detail))
