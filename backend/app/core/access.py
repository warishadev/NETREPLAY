"""Who may see and change what, for the public online server.

On the VM (no nginx in front) every request has full access, exactly as before.

On the public server, nginx adds `X-NetReplay-Public: 1` to every request it
forwards (and overwrites any value a browser sends), and the app sends a random
`X-Visitor-Id` that it keeps in the browser. Then:

- demo items (owner = NULL: everything loaded by the setup scripts) are visible
  to everyone and can't be changed or deleted;
- items a visitor creates (topologies, scenarios, runs) are stored with their
  visitor id, and only that browser can see, change or delete them.

Scripts run on the server itself talk to the backend directly (not through
nginx), so they keep full access and anything they create is a demo item.
"""

import re
from dataclasses import dataclass

from fastapi import HTTPException, Request

_VISITOR_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")


@dataclass(frozen=True)
class Access:
    public: bool
    visitor: str | None

    def sees(self, row) -> bool:
        """Visible: everything on the VM; on the public site, demos and your own items."""
        if not self.public:
            return True
        return row.owner is None or (self.visitor is not None and row.owner == self.visitor)

    def owns(self, row) -> bool:
        """Changeable: everything on the VM; on the public site, only your own items."""
        if not self.public:
            return True
        return self.visitor is not None and row.owner == self.visitor

    def read_only(self, row) -> bool:
        return not self.owns(row)

    def new_owner(self) -> str | None:
        """Owner for a new item: the visitor on the public site, nobody (a demo) otherwise."""
        if not self.public:
            return None
        if self.visitor is None:
            raise HTTPException(400, "missing visitor id; reload the page and try again")
        return self.visitor

    def require_change(self, row, what: str):
        if not self.owns(row):
            raise HTTPException(403, f"this {what} is part of the demo and can't be changed or deleted; "
                                     f"use Duplicate to make your own copy")


def get_access(request: Request) -> Access:
    public = request.headers.get("x-netreplay-public") == "1"
    visitor = request.headers.get("x-visitor-id") or request.query_params.get("visitor")
    if visitor is not None and not _VISITOR_ID.match(visitor):
        visitor = None
    return Access(public=public, visitor=visitor)
