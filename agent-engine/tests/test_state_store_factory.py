from orchestrator.state_store import InMemoryStateStore, PostgresStateStore, StateStore, create_state_store


def test_state_store_alias_is_in_memory():
    assert StateStore is InMemoryStateStore


def test_create_state_store_returns_in_memory_for_memory_sentinel():
    store = create_state_store(":memory:")
    assert isinstance(store, InMemoryStateStore)


def test_create_state_store_uses_postgres_for_url_without_connecting(monkeypatch):
    created = {}

    def fake_init(self, database_url):
        created["url"] = database_url

    monkeypatch.setattr(PostgresStateStore, "__init__", fake_init)

    store = create_state_store("postgresql://user:pass@localhost:5432/strategy")

    assert isinstance(store, PostgresStateStore)
    assert created["url"] == "postgresql://user:pass@localhost:5432/strategy"


def test_create_state_store_uses_postgres_backend_without_connecting(monkeypatch):
    created = {}

    def fake_init(self, database_url):
        created["url"] = database_url

    monkeypatch.setattr(PostgresStateStore, "__init__", fake_init)

    store = create_state_store("postgresql://example/db", backend="postgres")

    assert isinstance(store, PostgresStateStore)
    assert created["url"] == "postgresql://example/db"
