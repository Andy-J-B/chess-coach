"""Compatibility surface for the API routers (docs/07 imports ``app.coach.explainer``)."""

from app.coach.service import explain_move, explain_profile

__all__ = ["explain_move", "explain_profile"]
