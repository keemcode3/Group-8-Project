"""Phase 1 public menu WSGI composition; ordering routes are not enabled."""

from .adapters.postgres import PostgresConnection, PostgresMenuRepository
from .app import RetroBitesApp
from .controllers import MenuController
from .models import AuthContext


class PublicMenuAuthenticator:
    def authenticate(self, environ: dict) -> AuthContext:
        return AuthContext(None)


def create_menu_app(database_url: str | None = None) -> RetroBitesApp:
    return RetroBitesApp(PublicMenuAuthenticator(),
                         MenuController(PostgresMenuRepository(PostgresConnection(database_url))),
                         None, None, None, None, None)


if __name__ == "__main__":
    from wsgiref.simple_server import make_server

    with make_server("127.0.0.1", 8000, create_menu_app()) as server:
        server.serve_forever()
