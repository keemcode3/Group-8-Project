"""Read-only PostgreSQL menu adapter. No migrations or mock fallback."""

import os
from contextlib import contextmanager

from ..models import Customization, MenuItem, Money


class PostgresConnection:
    """Open a short-lived, read-only transaction per repository operation."""

    def __init__(self, database_url: str | None = None):
        self._database_url = database_url or os.environ.get("DATABASE_URL") or os.environ.get("RETROBITES_DATABASE_URL")
        if not self._database_url:
            raise ValueError("DATABASE_URL or RETROBITES_DATABASE_URL is required")

    @contextmanager
    def connect(self):
        import psycopg
        from psycopg.rows import dict_row

        with psycopg.connect(self._database_url, connect_timeout=10, row_factory=dict_row) as connection:
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            connection.execute("SET LOCAL statement_timeout = '10s'")
            yield connection


class PostgresMenuRepository:
    def __init__(self, connections: PostgresConnection):
        self.connections = connections

    def _read(self, item_id: str | None = None) -> list[MenuItem]:
        query = """
            SELECT i.public_id, i.name, i.price_cents, i.currency,
                   i.is_available, c.public_id AS category_public_id,
                   c.name AS category_name, o.public_id AS option_public_id,
                   o.name AS option_name, o.price_delta_cents, o.is_available AS option_available
            FROM menu_items i
            JOIN menu_categories c ON c.category_id = i.category_id
            LEFT JOIN menu_item_options o ON o.menu_item_id = i.menu_item_id
            WHERE c.is_active
        """
        parameters = ()
        if item_id is not None:
            query += " AND i.public_id = %s"
            parameters = (item_id,)
        query += " ORDER BY c.display_order, c.public_id, i.display_order, i.public_id, o.public_id"
        with self.connections.connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        grouped = {}
        for row in rows:
            entry = grouped.setdefault(row["public_id"], (row, []))
            if row["option_public_id"] is not None:
                entry[1].append(Customization(row["option_public_id"], row["option_name"],
                    Money(row["price_delta_cents"], row["currency"].strip()), row["option_available"]))
        return [MenuItem(id=row["public_id"], name=row["name"],
                         price=Money(row["price_cents"], row["currency"].strip()),
                         available=row["is_available"], customizations=tuple(options),
                         category_id=row["category_public_id"], category_name=row["category_name"])
                for row, options in grouped.values()]

    def list(self) -> list[MenuItem]:
        return self._read()

    def get(self, item_id: str) -> MenuItem | None:
        items = self._read(item_id)
        return items[0] if items else None

    def get_customizations(self, item_public_id: str) -> frozenset[str] | None:
        item = self.get(item_public_id)
        return item.option_ids if item else None
