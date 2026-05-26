"""Application-facing collaboration read models."""

from backend.domain.routing import collaboration_topology


def build_collaboration_state() -> dict:
    """Expose the team topology without coupling the UI to domain internals."""
    return collaboration_topology()

