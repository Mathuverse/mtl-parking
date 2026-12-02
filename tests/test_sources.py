from mtl_parking.loader.sources import SOURCES, Col


def test_keys_and_paths_are_unique() -> None:
    assert len({s.key for s in SOURCES}) == len(SOURCES)
    assert len({s.path for s in SOURCES}) == len(SOURCES)
    assert len({s.resource_id for s in SOURCES}) == len(SOURCES)


def test_target_columns_are_unique_snake_case() -> None:
    for s in SOURCES:
        targets = [c.target for c in s.columns]
        assert len(set(targets)) == len(targets), s.key
        assert all(t == t.lower() and " " not in t for t in targets), s.key
        assert "src_row" not in targets and "geom" not in targets, s.key


def test_checked_columns_exist() -> None:
    for s in SOURCES:
        by_target = {c.target: c for c in s.columns}
        for name in s.unique:
            assert name in by_target, (s.key, name)
        if s.lon_lat:
            assert all(by_target[n].type is Col.FLOAT for n in s.lon_lat), s.key
