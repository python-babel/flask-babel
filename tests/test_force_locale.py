from threading import Semaphore, Thread

import flask
import pytest
from babel import Locale, UnknownLocaleError

import flask_babel as babel


def test_force_locale():
    app = flask.Flask(__name__)
    babel.Babel(app, locale_selector=lambda: "de_DE")

    with app.test_request_context():
        assert str(babel.get_locale()) == "de_DE"
        with babel.force_locale("en_US"):
            assert str(babel.get_locale()) == "en_US"
        assert str(babel.get_locale()) == "de_DE"


def test_force_locale_with_threading():
    app = flask.Flask(__name__)
    babel.Babel(app, locale_selector=lambda: "de_DE")

    semaphore = Semaphore(value=0)

    def first_request():
        with app.test_request_context(), babel.force_locale("en_US"):
            assert str(babel.get_locale()) == "en_US"
            semaphore.acquire()

    thread = Thread(target=first_request)
    thread.start()

    try:
        with app.test_request_context():
            assert str(babel.get_locale()) == "de_DE"
    finally:
        semaphore.release()
        thread.join()


def test_force_locale_with_threading_and_app_context():
    app = flask.Flask(__name__)
    babel.Babel(app, locale_selector=lambda: "de_DE")

    semaphore = Semaphore(value=0)

    def first_app_context():
        with app.app_context(), babel.force_locale("en_US"):
            assert str(babel.get_locale()) == "en_US"
            semaphore.acquire()

    thread = Thread(target=first_app_context)
    thread.start()

    try:
        with app.app_context():
            assert str(babel.get_locale()) == "de_DE"
    finally:
        semaphore.release()
        thread.join()


def test_refresh_during_force_locale():
    app = flask.Flask(__name__)
    babel.Babel(app, locale_selector=lambda: "de_DE")

    with app.test_request_context(), babel.force_locale("en_US"):
        assert str(babel.get_locale()) == "en_US"
        babel.refresh()
        assert str(babel.get_locale()) == "en_US"


@pytest.mark.parametrize("refresh", [False, True])
def test_refresh_invalidates_cached_selection_inside_force_locale(refresh: bool):
    app = flask.Flask(__name__)
    selected = "en"
    babel.Babel(app, locale_selector=lambda: selected)

    with app.test_request_context():
        assert str(babel.get_locale()) == "en"
        with babel.force_locale("fr"):
            with babel.force_locale("ja"):
                selected = "de"
                if refresh:
                    babel.refresh()
                assert str(babel.get_locale()) == "ja"
            assert str(babel.get_locale()) == "fr"

        assert str(babel.get_locale()) == ("de" if refresh else "en")
        assert babel.gettext("Yes") == ("Ja" if refresh else "Yes")


def test_refresh_after_nested_force_locale():
    app = flask.Flask(__name__)
    babel.Babel(app, default_locale="en")

    with app.test_request_context():
        with babel.force_locale("de"):
            with babel.force_locale("fr"):
                babel.refresh()
                assert str(babel.get_locale()) == "fr"
            babel.refresh()
            assert babel.gettext("Yes") == "Ja"
        babel.refresh()
        assert str(babel.get_locale()) == "en"


def test_refresh_after_exception_in_nested_force_locale():
    app = flask.Flask(__name__)
    babel.Babel(app)

    with app.test_request_context(), babel.force_locale("de"):
        with pytest.raises(RuntimeError), babel.force_locale("fr"):
            raise RuntimeError
        babel.refresh()
        assert str(babel.get_locale()) == "de"


@pytest.mark.parametrize(
    "forced, expected",
    [
        ("en-US", "en_US"),
        ("zh-Hant-TW", "zh_Hant_TW"),
        ("en_US", "en_US"),
        (Locale("en", territory="US"), "en_US"),
    ],
)
def test_force_locale_names(forced: str | Locale, expected: str):
    app = flask.Flask(__name__)
    babel.Babel(app, locale_selector=lambda: "de_DE")

    with app.test_request_context():
        with babel.force_locale(forced):
            assert str(babel.get_locale()) == expected
        assert str(babel.get_locale()) == "de_DE"


@pytest.mark.parametrize(
    "forced, error",
    [("en--US", ValueError), ("zz-ZZ", UnknownLocaleError)],
)
def test_force_invalid_locale(forced: str, error: type[Exception]):
    app = flask.Flask(__name__)
    babel.Babel(app, locale_selector=lambda: "de_DE")

    with app.test_request_context():
        with pytest.raises(error), babel.force_locale(forced):
            pass
        assert str(babel.get_locale()) == "de_DE"

        with babel.force_locale("fr"):
            with pytest.raises(error), babel.force_locale(forced):
                pass
            babel.refresh()
            assert str(babel.get_locale()) == "fr"
