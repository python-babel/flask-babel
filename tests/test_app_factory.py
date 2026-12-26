from typing import Any

import flask
import pytest
from babel import Locale
from typing_extensions import override

import flask_babel as babel
from flask_babel import get_babel


def test_app_factory():
    b = babel.Babel()

    def locale_selector():
        return "de_DE"

    def create_app():
        app_ = flask.Flask(__name__)
        b.init_app(app_, default_locale="en_US", locale_selector=locale_selector)
        return app_

    app = create_app()
    with app.test_request_context():
        assert str(babel.get_locale()) == "de_DE"
        assert babel.gettext("Hello %(name)s!", name="Peter") == "Hallo Peter!"


def test_options_without_an_app():
    """
    Ensure options passed to Babel() without an application are used once
    an application is initialized.
    """

    def select_locale():
        return "de_DE"

    def select_timezone():
        return "Europe/Vienna"

    b = babel.Babel(
        default_locale="ja",
        default_domain="myapp",
        default_translation_directories="translations_different_domain",
        default_timezone="Asia/Tokyo",
        locale_selector=select_locale,
        timezone_selector=select_timezone,
    )
    app = flask.Flask(__name__)
    b.init_app(app)

    config = get_babel(app)
    assert config.default_locale == "ja"
    assert config.default_domain == "myapp"
    assert config.default_directories == ["translations_different_domain"]
    assert config.default_timezone == "Asia/Tokyo"
    assert config.locale_selector is select_locale
    assert config.timezone_selector is select_timezone

    with app.test_request_context():
        assert str(babel.get_locale()) == "de_DE"
        assert str(babel.get_timezone()) == "Europe/Vienna"
        # Only translated in the "myapp" domain of the directory above.
        assert babel.gettext("Good bye") == "Auf Wiedersehen"


def test_default_options():
    app = flask.Flask(__name__)
    babel.Babel().init_app(app)

    config = get_babel(app)
    assert config.default_locale == "en"
    assert config.default_domain == "messages"
    assert config.default_directories == ["translations"]
    assert config.default_timezone == "UTC"
    assert config.locale_selector is None
    assert config.timezone_selector is None


def test_init_app_overrides_options():
    b = babel.Babel(default_locale="ja", locale_selector=lambda: "ja")
    app = flask.Flask(__name__)
    b.init_app(app, default_locale="de_DE", locale_selector=lambda: "de")

    assert get_babel(app).default_locale == "de_DE"
    with app.test_request_context():
        assert str(babel.get_locale()) == "de"


def test_config_overrides_options():
    app = flask.Flask(__name__)
    app.config["BABEL_DEFAULT_LOCALE"] = "fr"
    babel.Babel(default_locale="ja").init_app(app, default_locale="de_DE")

    assert get_babel(app).default_locale == "fr"


def test_options_are_shared_between_apps():
    """
    Ensure options passed to Babel() apply to every application it
    initializes, and that overriding one for a single application leaves
    the others alone.
    """
    b = babel.Babel(default_locale="ja", locale_selector=lambda: "de_DE")

    app1 = flask.Flask(__name__)
    b.init_app(app1)

    app2 = flask.Flask(__name__)
    b.init_app(app2, locale_selector=lambda: "en_US")

    app3 = flask.Flask(__name__)
    b.init_app(app3)

    for app, expected in ((app1, "de_DE"), (app2, "en_US"), (app3, "de_DE")):
        assert get_babel(app).default_locale == "ja"
        with app.test_request_context():
            assert str(babel.get_locale()) == expected


def test_unknown_option():
    options: dict[str, Any] = {"not_a_real_option": True}
    with pytest.raises(TypeError):
        babel.Babel(**options)

    app = flask.Flask(__name__)
    with pytest.raises(TypeError):
        babel.Babel().init_app(app, **options)
    assert "babel" not in app.extensions


def test_positional_options():
    first = flask.Flask(__name__)
    b = babel.Babel(first, None, True, "de")
    second = flask.Flask(__name__)
    b.init_app(second, "fr")

    assert get_babel(first).default_locale == "de"
    assert get_babel(second).default_locale == "fr"


def test_options_reach_overridden_init_app():
    class FrenchBabel(babel.Babel):
        @override
        def init_app(
            self,
            app: flask.Flask,
            default_locale: str | Locale | None = "fr",
            *args: Any,
            **kwargs: Any,
        ) -> None:
            super().init_app(app, default_locale, *args, **kwargs)

    app = flask.Flask(__name__)
    FrenchBabel(app, default_locale="de")
    assert get_babel(app).default_locale == "de"

    app = flask.Flask(__name__)
    FrenchBabel(app)
    assert get_babel(app).default_locale == "fr"
