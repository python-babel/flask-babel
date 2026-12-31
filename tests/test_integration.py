import pickle
from pathlib import Path

import flask
import pytest
from babel import localedata
from babel.messages import Catalog, mofile
from babel.support import NullTranslations
from markupsafe import Markup

import flask_babel as babel
from flask_babel import get_translations, gettext, lazy_gettext


def test_no_request_context():
    b = babel.Babel()
    app = flask.Flask(__name__)
    b.init_app(app)

    with app.app_context():
        assert isinstance(get_translations(), NullTranslations)


def test_multiple_directories():
    """
    Ensure we can load translations from multiple directories.

    This also ensures that directories without any translation files
    are not taken into account.
    """
    b = babel.Babel()
    app = flask.Flask(__name__)

    app.config.update(
        {
            "BABEL_TRANSLATION_DIRECTORIES": "translations;renamed_translations",
            "BABEL_DEFAULT_LOCALE": "de_DE",
        }
    )

    b.init_app(app)

    with app.test_request_context():
        translations = sorted(b.list_translations(), key=str)

        assert len(translations) == 4
        assert str(translations[0]) == "de"
        assert str(translations[1]) == "de"
        assert str(translations[2]) == "de_DE"
        assert str(translations[3]) == "ja"

        assert gettext("Hello %(name)s!", name="Peter") == "Hallo Peter!"


def test_domain_directory_strings_and_lists():
    domain = babel.Domain(translation_directories="translations;plugin")
    assert domain.translation_directories == ["translations", "plugin"]

    paths = ["translations;plugin"]
    domain = babel.Domain(translation_directories=paths)
    paths.clear()
    assert domain.translation_directories == ["translations;plugin"]


def test_directory_iterator_can_load_more_than_one_locale():
    app = flask.Flask(__name__)
    babel.Babel(app, default_locale="de")
    translation_path = str(Path(__file__).with_name("translations"))
    domain = babel.Domain(translation_directories=iter([translation_path]))

    with app.test_request_context():
        domain.as_default()
        assert gettext("Hello %(name)s!", name="Peter") == "Hallo Peter!"
        with babel.force_locale("ja"):
            assert gettext("Hello %(name)s!", name="Peter") == "こんにちは Peter!"


@pytest.mark.parametrize(
    ("locale", "catalogs", "expected"),
    [
        ("zh_TW", ["zh_TW"], "zh_TW"),
        ("zh-CN", ["zh_CN"], "zh_CN"),
        ("zh_Hant_TW", ["zh_TW"], "zh_TW"),
        ("zh_TW", ["zh", "zh_TW"], "zh_TW"),
        ("zh_TW", ["zh", "zh_TW", "zh_Hant_TW"], "zh_Hant_TW"),
        ("zh_TW", ["zh"], "zh"),
        ("sr_Latn_RS", ["sr_RS"], "Hello"),
        pytest.param(
            "az_Arab_TR",
            ["az"],
            "az",
            marks=pytest.mark.skipif(
                not localedata.exists("az_Arab_TR"),
                reason="This Babel version has no data for the locale",
            ),
        ),
    ],
)
def test_catalog_name_without_script(
    tmp_path: Path, locale: str, catalogs: list[str], expected: str
):
    for name in catalogs:
        catalog = Catalog(locale=name)
        catalog.add("Hello", name)
        path = tmp_path / name / "LC_MESSAGES" / "messages.mo"
        path.parent.mkdir(parents=True)
        with path.open("wb") as file:
            mofile.write_mo(file, catalog)

    app = flask.Flask(__name__)
    babel.Babel(
        app, default_locale=locale, default_translation_directories=str(tmp_path)
    )

    with app.test_request_context():
        assert gettext("Hello") == expected


def test_multiple_directories_multiple_domains():
    """
    Ensure we can load translations from multiple directories with a
    custom domain.
    """
    b = babel.Babel()
    app = flask.Flask(__name__)

    app.config.update(
        {
            "BABEL_TRANSLATION_DIRECTORIES": "renamed_translations;translations_different_domain",
            "BABEL_DEFAULT_LOCALE": "de_DE",
            "BABEL_DOMAIN": "messages;myapp",
        }
    )

    b.init_app(app)

    with app.test_request_context():
        translations = b.list_translations()

        assert len(translations) == 3
        assert str(translations[0]) == "de"
        assert str(translations[1]) == "de"
        assert str(translations[2]) == "de_DE"

        assert gettext("Hello %(name)s!", name="Peter") == "Hallo Peter!"
        assert gettext("Good bye") == "Auf Wiedersehen"


def test_multiple_directories_different_domain():
    """
    Ensure we can load translations from multiple directories with a
    custom domain.
    """
    b = babel.Babel()
    app = flask.Flask(__name__)

    app.config.update(
        {
            "BABEL_TRANSLATION_DIRECTORIES": "translations_different_domain;renamed_translations",
            "BABEL_DEFAULT_LOCALE": "de_DE",
            "BABEL_DOMAIN": "myapp",
        }
    )

    b.init_app(app)

    with app.test_request_context():
        translations = b.list_translations()

        assert len(translations) == 3
        assert str(translations[0]) == "de"
        assert str(translations[1]) == "de"
        assert str(translations[2]) == "de_DE"

        assert gettext("Hello %(name)s!", name="Peter") == "Hallo Peter!"
        assert gettext("Good bye") == "Auf Wiedersehen"


def test_different_domain():
    """
    Ensure we can load translations from multiple directories.
    """
    b = babel.Babel()
    app = flask.Flask(__name__)

    app.config.update(
        {
            "BABEL_TRANSLATION_DIRECTORIES": "translations_different_domain",
            "BABEL_DEFAULT_LOCALE": "de_DE",
            "BABEL_DOMAIN": "myapp",
        }
    )

    b.init_app(app)

    with app.test_request_context():
        translations = b.list_translations()

        assert len(translations) == 2
        assert str(translations[0]) == "de"
        assert str(translations[1]) == "de_DE"

        assert gettext("Good bye") == "Auf Wiedersehen"


def test_lazy_old_style_formatting():
    lazy_string = lazy_gettext("Hello %(name)s")
    assert lazy_string % {"name": "test"} == "Hello test"

    lazy_string = lazy_gettext("test")
    template = "Hello %s"
    assert template % lazy_string == "Hello test"


def test_lazy_translations_in_html():
    app = flask.Flask(__name__)
    babel.Babel(app, default_locale="de")
    name = "<A & B>"
    label = lazy_gettext("Hello %(name)s!", name=name)
    message = lazy_gettext("<em>{name}</em>")

    with app.test_request_context():
        rendered = flask.render_template_string(
            "{{ label }} {{ message }}",
            label=str(label),
            message=Markup(str(message)).format(name=name),
        )

    assert rendered == "Hallo &lt;A &amp; B&gt;! <em>&lt;A &amp; B&gt;</em>"


def test_lazy_pickling():
    lazy_string = lazy_gettext("Foo")
    pickled = pickle.dumps(lazy_string)
    unpickled = pickle.loads(pickled)

    assert unpickled == lazy_string
