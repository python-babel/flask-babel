import flask
import pytest
from babel import Locale, UnknownLocaleError

import flask_babel as babel


@pytest.mark.parametrize(
    "selected, expected",
    [
        ("pt-BR", "pt_BR"),
        ("zh-Hant-TW", "zh_Hant_TW"),
        ("pt_BR", "pt_BR"),
        ("en_US.UTF-8", "en_US"),
        ("de_DE@custom-modifier", "de_DE@custom-modifier"),
        ("en", "en"),
        (Locale("pt", territory="BR"), "pt_BR"),
        (None, "de_DE"),
    ],
)
def test_locale_selector(selected: str | Locale | None, expected: str):
    app = flask.Flask(__name__)
    calls: list[bool] = []

    def select_locale():
        calls.append(True)
        return selected

    babel.Babel(app, default_locale="de_DE", locale_selector=select_locale)
    with app.test_request_context():
        locale = babel.get_locale()
        assert str(locale) == expected
        assert babel.get_locale() is locale
        assert len(calls) == 1
        babel.refresh()
        assert str(babel.get_locale()) == expected
        assert len(calls) == 2


@pytest.mark.parametrize(
    "selected, error",
    [("pt--BR", ValueError), ("zz-ZZ", UnknownLocaleError)],
)
def test_invalid_locale_selector(selected: str, error: type[Exception]):
    app = flask.Flask(__name__)
    babel.Babel(app, locale_selector=lambda: selected)
    with app.test_request_context(), pytest.raises(error):
        babel.get_locale()


@pytest.mark.parametrize(
    "default, expected",
    [
        ("pt-BR", "pt_BR"),
        ("zh-Hant-TW", "zh_Hant_TW"),
        ("pt_BR", "pt_BR"),
        (Locale("pt", territory="BR"), "pt_BR"),
    ],
)
@pytest.mark.parametrize("from_config", [True, False])
def test_default_locale(default: str | Locale, expected: str, from_config: bool):
    app = flask.Flask(__name__)
    if from_config:
        app.config["BABEL_DEFAULT_LOCALE"] = default
        b = babel.Babel(app)
    else:
        b = babel.Babel(app, default_locale=default)

    with app.test_request_context():
        assert str(b.default_locale) == expected
        assert str(babel.get_locale()) == expected


def test_hyphenated_default_locale_loads_translations():
    app = flask.Flask(__name__)
    babel.Babel(app, default_locale="de-DE")

    with app.test_request_context():
        assert babel.gettext("Hello %(name)s!", name="Peter") == "Hallo Peter!"


@pytest.mark.parametrize(
    "default, error",
    [("pt--BR", ValueError), ("zz-ZZ", UnknownLocaleError)],
)
def test_invalid_default_locale(default: str, error: type[Exception]):
    app = flask.Flask(__name__)
    babel.Babel(app, default_locale=default)
    with app.test_request_context(), pytest.raises(error):
        babel.get_locale()
