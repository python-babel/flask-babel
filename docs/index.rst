Flask-Babel
===========

.. module:: flask_babel

Flask-Babel helps `Flask`_ applications translate messages and format dates,
times and numbers for each user. It uses `Babel`_ for locale data and
:mod:`gettext` for translations.

.. _installation-requirements:

Installation
------------

Flask-Babel 5 requires Python 3.11 or later. Install it from PyPI::

    $ python -m pip install Flask-Babel

Pip also installs Flask 3.0 or later, Babel 2.12 or later and Jinja 3.1
or later. If you use Flask-Babel 4, see :ref:`upgrade-v5`.

Configuration
-------------

Set the application configuration before you initialize :class:`Babel`::

    from flask import Flask
    from flask_babel import Babel

    app = Flask(__name__)
    babel = Babel(app)

To disable the Jinja filters and translation functions, pass
``configure_jinja=False`` to :class:`Babel`.

=============================== =============================================
Configuration key               Description
=============================== =============================================
`BABEL_DEFAULT_LOCALE`          The default locale. Defaults to ``'en'``.
`BABEL_DEFAULT_TIMEZONE`        The timezone for display. Defaults to
                                ``'UTC'``.
`BABEL_TRANSLATION_DIRECTORIES` Translation directories, relative to
                                ``app.root_path`` or absolute. Separate paths
                                with semicolons. Defaults to ``translations``.
`BABEL_DOMAIN`                  The catalog name without the ``.mo`` suffix.
                                Defaults to ``messages``.
=============================== =============================================

To use a different domain for each directory, list the domains in the
same order as the directories. For example, these settings select
``messages.mo`` in the first directory and ``myapp.mo`` in the second::

    app = Flask(__name__)
    app.config.update(
        BABEL_TRANSLATION_DIRECTORIES="translations;plugin/translations",
        BABEL_DOMAIN="messages;myapp",
    )
    babel = Babel(app)

To select a locale or timezone for each user, pass a ``locale_selector``
or ``timezone_selector`` function to :class:`Babel` or :meth:`Babel.init_app`.
Flask-Babel calls each selector on first use and caches the result.
If a selector returns ``None``, Flask-Babel uses the application default.

If a user changes their preferences during a request, call :func:`refresh`
to clear the cached results. To change the locale temporarily, use
:func:`force_locale`.

The locale selector may return a Babel ``Locale`` object or a locale name.
Locale names, here as well as in ``BABEL_DEFAULT_LOCALE`` and
:func:`force_locale`, may use underscores (``pt_BR``) or hyphens (``pt-BR``)
to separate their components.

Example selector functions::

    from flask import g, request

    def get_locale():
        # if a user is logged in, use the locale from the user settings
        user = getattr(g, 'user', None)
        if user is not None:
            return user.locale
        # otherwise try to guess the language from the user accept
        # header the browser transmits.  We support de/fr/en in this
        # example.  The best match wins.
        return request.accept_languages.best_match(['de', 'fr', 'en'])

    def get_timezone():
        user = getattr(g, 'user', None)
        if user is not None:
            return user.timezone

    app = Flask(__name__)
    babel = Babel(app, locale_selector=get_locale, timezone_selector=get_timezone)

The example above assumes that the current user is stored on the
:data:`flask.g` object.

Choosing a catalog per request
------------------------------

Two blueprints can use different translations for the same message and
locale. Create a :class:`Domain` for each directory and call
:meth:`Domain.as_default` before translating messages in the request.
After initializing Flask-Babel with ``babel = Babel(app)``, register a
``before_request`` handler::

    import os
    from flask import request
    from flask_babel import Domain

    catalogs = {
        name: Domain([os.path.join(app.root_path, "translations", name)])
        for name in ("retail", "wholesale")
    }

    @app.before_request
    def select_catalog():
        catalog = catalogs.get(request.blueprint, babel.domain_instance)
        catalog.as_default()

The ``retail`` blueprint now looks for English translations in
``translations/retail/en/LC_MESSAGES/messages.mo``. Requests outside
these two blueprints use the application's configured default domain,
:attr:`Babel.domain_instance`.

Jinja Filters
-------------

By default, :meth:`Babel.init_app` registers these filters in Jinja.

==================== ===========================
Filter               Python function
==================== ===========================
``datetimeformat``   :func:`format_datetime`
``dateformat``       :func:`format_date`
``timeformat``       :func:`format_time`
``timedeltaformat``  :func:`format_timedelta`
``numberformat``     :func:`format_number`
``decimalformat``    :func:`format_decimal`
``currencyformat``   :func:`format_currency`
``percentformat``    :func:`format_percent`
``scientificformat`` :func:`format_scientific`
==================== ===========================

For example, ``{{ price|currencyformat("USD") }}`` displays a price in
US dollars according to the current locale.

Formatting Dates
----------------

By default, :func:`format_datetime` converts a datetime to the user's
timezone. It treats naive datetimes as UTC. Use :func:`format_date` or
:func:`format_time` to display only the date or time. :func:`format_date`
also accepts Unix timestamps in seconds.

The following example uses a custom `Babel`_ date pattern. Uppercase
``MM`` represents the month and lowercase ``mm`` represents minutes.

>>> from datetime import UTC, datetime
>>> from flask import Flask
>>> from flask_babel import Babel, force_locale, format_datetime
>>> app = Flask(__name__)
>>> babel = Babel(app)
>>> stamp = datetime(1987, 3, 5, 17, 12, tzinfo=UTC)
>>> with app.test_request_context():
...     print(format_datetime(stamp, "dd/MM/yyyy HH:mm"))
...     with force_locale("de"):
...         print(format_datetime(stamp, "EEEE, d. MMMM yyyy H:mm"))
05/03/1987 17:12
Donnerstag, 5. März 1987 17:12

To express a duration in words, use :func:`format_timedelta`.

>>> from datetime import timedelta
>>> from flask_babel import format_timedelta
>>> with app.test_request_context():
...     print(format_timedelta(timedelta(hours=2), add_direction=True))
in 2 hours

Formatting Numbers
------------------

Use :func:`force_locale` to format a value for a different audience.
When the block ends, Flask-Babel restores the previous locale.

>>> from flask import Flask
>>> from flask_babel import Babel, force_locale, format_currency, format_decimal
>>> from flask_babel import format_number, format_percent, format_scientific
>>> app = Flask(__name__)
>>> babel = Babel(app)
>>> with app.test_request_context():
...     print(format_number(1099))
...     print(format_currency(1099.98, "USD"))
...     print(format_percent(0.34))
...     print(format_scientific(10000))
...     with force_locale("de"):
...         print(format_decimal(1099.98))
...     print(format_decimal(1099.98))
1,099
$1,099.98
34%
1E4
1.099,98
1,099.98

To omit the thousands separator, pass ``group_separator=False`` to
:func:`format_decimal`, :func:`format_currency` or :func:`format_percent`.

Using Translations
------------------

Use :func:`gettext` for a single message. If the form of a message depends
on a count, use :func:`ngettext` so the translator can supply the plural
forms for the target language::

    from flask_babel import gettext, ngettext

    gettext("A simple string")
    gettext("Value: %(value)s", value=42)
    ngettext("%(num)d apple", "%(num)d apples", number_of_apples)

For a message that you define outside a request, use :func:`lazy_gettext`.
Flask-Babel selects the translation when you use the value as a string::

    from flask_babel import lazy_gettext

    success_message = lazy_gettext("The form was successfully saved.")

.. rubric:: Lazy translations in HTML

A lazy translation implements ``__html__``, so Jinja treats it as HTML.
For plain text, pass ``str(label)`` to the template during the request so
that Jinja's HTML autoescaping applies.

If the message and its translations contain trusted HTML, keep the
unformatted message lazy.  Inside the request, wrap the translated
format string in ``Markup`` **before** interpolating plain text::

    from flask_babel import lazy_gettext
    from markupsafe import Markup

    label = lazy_gettext("Yes")
    message = lazy_gettext("<em>{name}</em>")

    def render_message(name):
        return Markup(str(message)).format(name=name)

For example, with the original English message, ``render_message("A & B")``
returns ``<em>A &amp; B</em>``.  Wrapping the result of ``.format()`` instead
would mark the inserted name as trusted HTML too.

Translating Applications
------------------------

After you mark messages for translation, use Babel's ``pybabel`` command
to extract them from your Python files and Jinja templates. Save this
mapping as ``babel.cfg`` in your project directory.

.. code-block:: ini

    [python: **.py]
    [jinja2: **/templates/**.html]

Create a message template. The ``-k lazy_gettext`` option includes calls
to :func:`lazy_gettext` alongside :func:`gettext` and :func:`ngettext`::

    $ pybabel extract -F babel.cfg -k lazy_gettext -o messages.pot .

Create a catalog for each language. For example, if you run the command
from the application root, this creates a German catalog in the default
translation directory::

    $ pybabel init -i messages.pot -d translations -l de

Edit ``translations/de/LC_MESSAGES/messages.po`` to add the translations.
Compile the catalog into a ``.mo`` file for Flask-Babel::

    $ pybabel compile -d translations

When source messages change, repeat the extraction step to update
``messages.pot``. Then merge the changes into the existing catalogs::

    $ pybabel update -i messages.pot -d translations

Babel marks approximate matches as ``fuzzy``. Review each match and
remove the flag once the translation is correct. Compile the catalogs
again to include the changes.

Reloading Translations
----------------------

Flask-Babel caches compiled translations. After you compile a catalog,
restart the server. During development, you can configure the Flask
`reloader`_ to watch the compiled file and restart the server for you::

    $ flask run --debug --extra-files app/translations/de/LC_MESSAGES/messages.mo

.. _upgrade-v5:

Upgrading from Flask-Babel 4
----------------------------

Check the :ref:`installation-requirements` before you upgrade.

Timezones and daylight saving time
``````````````````````````````````

Flask-Babel 5 uses Python's `zoneinfo`_ module. On Windows, pip installs
``tzdata`` automatically. On other systems without a timezone database,
add ``tzdata`` to your application's dependencies.

For a timezone name such as ``"Europe/Vienna"``, :func:`get_timezone`
and :attr:`Babel.default_timezone` now return a ``ZoneInfo`` object.
If your code reads ``tz.zone``, use ``tz.key`` for these objects.
To attach a ``ZoneInfo`` timezone to a naive local time, use
``local_time.replace(tzinfo=tz)`` in place of ``tz.localize(local_time)``.
To convert an aware datetime, use ``dt.astimezone(tz)``.

A timezone selector can still return any ``tzinfo`` object. If your
application imports ``pytz``, declare it as a direct dependency.

When clocks go back, the same local time occurs twice. With a
``ZoneInfo`` timezone, :func:`to_utc` now interprets a naive local
datetime as the first occurrence by default. Set ``fold=1`` to retain
the previous behavior. For example, New York repeated the hour from
1 to 2 a.m. on November 3, 2024.

>>> from datetime import datetime
>>> from flask import Flask
>>> from flask_babel import Babel, to_utc
>>> app = Flask(__name__)
>>> babel = Babel(app, default_timezone="America/New_York")
>>> local_time = datetime(2024, 11, 3, 1, 30)
>>> with app.test_request_context():
...     print(to_utc(local_time))
...     print(to_utc(local_time.replace(fold=1)))
2024-11-03 05:30:00
2024-11-03 06:30:00

Relative dates
``````````````

With ``add_direction=True``, :func:`format_timedelta` and the
``timedeltaformat`` filter now describe future datetimes as “in 1 hour”
and past datetimes as “1 hour ago”. Remove any workaround that reverses
the direction. You can pass aware datetimes directly. Flask-Babel still
treats naive datetimes as UTC.

Application factories and translation domains
``````````````````````````````````````````````

Previously, ``Babel()`` ignored selector functions and locale, timezone,
directory and domain defaults if you omitted the application. Now each
application inherits those options. For example, to share a locale selector
across applications, use the ``get_locale`` selector from the configuration
example above::

    babel = Babel(locale_selector=get_locale)

    def create_app():
        app = Flask(__name__)
        babel.init_app(app)
        return app

To override a default for one application, pass the option to
:meth:`Babel.init_app`. Passing ``None`` keeps the constructor default.
Flask configuration takes precedence over both calls. Unknown constructor
options raise ``TypeError``. If a subclass accepts extra options, handle
them in its ``__init__`` method.

Each application now has its own translation domain, even if several
applications share a :class:`Babel` instance. The :attr:`Babel.domain_instance`
property is read-only. To select a domain, set ``BABEL_DOMAIN`` before
you initialize the application.

API
---

Configuration
`````````````

.. autoclass:: Babel
   :members:

Context Functions
`````````````````

.. autofunction:: get_translations

.. autofunction:: get_locale

.. autofunction:: get_timezone

Datetime Functions
``````````````````

.. autofunction:: to_user_timezone

.. autofunction:: to_utc

.. autofunction:: format_datetime

.. autofunction:: format_date

.. autofunction:: format_time

.. autofunction:: format_timedelta

Number Functions
``````````````````

.. autofunction:: format_number

.. autofunction:: format_decimal

.. autofunction:: format_currency

.. autofunction:: format_percent

.. autofunction:: format_scientific

Gettext Functions
`````````````````

.. autofunction:: gettext

.. autofunction:: ngettext

.. autofunction:: pgettext

.. autofunction:: npgettext

.. autofunction:: lazy_gettext

.. autofunction:: lazy_pgettext

.. autofunction:: lazy_npgettext

Low-Level API
`````````````

.. autoclass:: Domain
   :members: as_default

.. autofunction:: refresh

.. autofunction:: force_locale


.. _Flask: https://flask.palletsprojects.com/en/stable/
.. _babel: https://babel.pocoo.org/en/stable/
.. _zoneinfo: https://docs.python.org/3/library/zoneinfo.html
.. _reloader: https://flask.palletsprojects.com/en/stable/cli/#watch-and-ignore-files-with-the-reloader
