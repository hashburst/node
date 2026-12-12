import hashburst_node


def test_rc4_package_version_matches_release():
    assert hashburst_node.__version__ == "0.2.0-rc4"
