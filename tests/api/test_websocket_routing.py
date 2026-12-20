"""WebSocket routes must not inherit HTTP-only application dependencies."""

from deepglottt.api.main import app
from deepglottt.api.routers.auth import require_learning_surface
from tests.api.route_introspection import iter_effective_websocket_routes
