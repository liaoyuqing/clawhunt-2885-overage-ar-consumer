'''S2-SPACE seam: resolve display metadata for a booked space.'''
from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from ..models import SpaceRef


@dataclass(frozen=True)
class SpaceInfo:
    '''Display metadata used by invoice detail and the contract tab.'''

    space_id: uuid.UUID
    space_name: str
    space_kind: str


class SpaceCatalog:
    '''Port: lookup space metadata by space id.'''

    def lookup(self, session: Session, space_id: uuid.UUID) -> SpaceInfo | None:
        raise NotImplementedError


class TableSpaceCatalog(SpaceCatalog):
    '''Stub backed by the local space_refs table (S2-SPACE stand-in data).'''

    def lookup(self, session: Session, space_id: uuid.UUID) -> SpaceInfo | None:
        row = session.get(SpaceRef, space_id)
        if row is None or row.deleted_at is not None:
            return None
        return SpaceInfo(space_id=row.id, space_name=row.space_name, space_kind=row.space_kind)


DEFAULT_SPACE_CATALOG = TableSpaceCatalog()
