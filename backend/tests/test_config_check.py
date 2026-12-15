import pytest
from types import SimpleNamespace
from app.config_check import validate_runtime_config


def _s(app_env="dev", key=None, smtp=None):
    return SimpleNamespace(
        app_env=app_env,
        is_prod=(app_env.strip().lower() == "prod"),
        app_encryption_key=key, smtp_host=smtp,
    )


def test_dev_never_raises():
    validate_runtime_config(_s("dev"))            # no segreti → ok
    validate_runtime_config(_s("dev", None, None))


def test_prod_missing_key_raises():
    with pytest.raises(RuntimeError, match="APP_ENCRYPTION_KEY"):
        validate_runtime_config(_s("prod", key=None, smtp="smtp.x"))


def test_prod_without_smtp_host_ok():
    # la posta si può configurare da Amministrazione › Posta in uscita
    validate_runtime_config(_s("prod", key="k", smtp=None))


def test_prod_complete_ok():
    validate_runtime_config(_s("prod", key="k", smtp="smtp.x"))


def test_real_settings_is_prod():
    from app.config import Settings
    assert Settings(app_env="prod").is_prod is True
    assert Settings(app_env="PROD ").is_prod is True   # strip+lower
    assert Settings(app_env="dev").is_prod is False
    assert Settings().is_prod is False                 # default dev
