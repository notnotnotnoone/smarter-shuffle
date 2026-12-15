from shuffle import store
from shuffle.config import DiscoveryConfig, load_config
from shuffle.engine.controls import Controls


def db(tmp_path):
    path = str(tmp_path / "s.db")
    store.init_db(path)
    return path


def test_defaults_come_from_config(tmp_path):
    c = Controls(db(tmp_path), DiscoveryConfig())
    assert (c.reach, c.blend, c.paused) == (0.3, 0.33, False)


def test_nudge_clamps_and_persists(tmp_path):
    path = db(tmp_path)
    c = Controls(path, DiscoveryConfig())
    for _ in range(10):
        c.nudge("reach", 0.1)
    assert c.reach == 1.0
    assert Controls(path, DiscoveryConfig()).reach == 1.0
    assert c.nudge("blend", -1.0) == 0.0


def test_pause_persists_and_veto_is_memory_only(tmp_path):
    path = db(tmp_path)
    c = Controls(path, DiscoveryConfig())
    c.set_paused(True)
    c.veto("t1")
    c2 = Controls(path, DiscoveryConfig())
    assert c2.paused is True and c.is_vetoed("t1") and not c2.is_vetoed("t1")
    c.clear_veto("t1")
    assert not c.is_vetoed("t1")


def test_discovery_section_parses(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("discovery:\n  reach: 0.5\n  use_lastfm: false\n")
    d = load_config(str(p)).discovery
    assert d.reach == 0.5 and d.use_lastfm is False and d.pool_size_far == 4
