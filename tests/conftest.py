"""Silence foundation's pydantic deprecation noise (not this library's)."""


def pytest_configure(config):
    config.addinivalue_line(
        "filterwarnings",
        "ignore:Accessing the 'model_fields' attribute:DeprecationWarning",
    )
