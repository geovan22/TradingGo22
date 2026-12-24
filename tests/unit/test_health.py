from atalayacoin.application.health import check_health


def fail() -> None:
    raise ConnectionError("sin conexión")


def test_healthy_when_everything_responds() -> None:
    assert check_health({"database": lambda: None}).healthy


def test_one_failure_does_not_hide_the_others() -> None:
    report = check_health({"binance": fail, "database": lambda: None})

    assert not report.healthy
    assert report.components == {"binance": False, "database": True}
