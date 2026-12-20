from importlib.metadata import distribution


def test_package_is_installed_from_src_layout():
    import drivethru

    assert drivethru.__file__.endswith("src/drivethru/__init__.py")
    assert distribution("drivethru").metadata["Name"] == "drivethru"
