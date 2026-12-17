from app.core.config import _default_pool_size


def test_default_pool_size_scales_with_cores(monkeypatch):
    import app.core.config as config

    monkeypatch.setattr(config.os, "cpu_count", lambda: 2)
    assert _default_pool_size() == 1
    monkeypatch.setattr(config.os, "cpu_count", lambda: 4)
    assert _default_pool_size() == 2
    monkeypatch.setattr(config.os, "cpu_count", lambda: 10)
    assert _default_pool_size() == 4
    monkeypatch.setattr(config.os, "cpu_count", lambda: 32)
    assert _default_pool_size() == 4


def test_default_pool_size_never_zero(monkeypatch):
    import app.core.config as config

    monkeypatch.setattr(config.os, "cpu_count", lambda: None)
    assert _default_pool_size() == 1
