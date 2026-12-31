"""
flask_babel
~~~~~~~~~~~

Implements i18n/l10n support for Flask applications based on Babel.

:copyright: (c) 2013 by Armin Ronacher, Daniel Neuhäuser.
:license: BSD, see LICENSE for more details.
"""

import os
from collections.abc import Callable, Generator, Iterable, Iterator, MutableMapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from decimal import Decimal
from typing import Any, Literal, Protocol, cast
from zoneinfo import ZoneInfo

from babel import Locale, dates, numbers, support
from babel.core import UnknownLocaleError, get_locale_identifier
from babel.support import NullTranslations, Translations
from flask import Flask, current_app, g
from werkzeug.datastructures import ImmutableDict
from werkzeug.utils import cached_property

from flask_babel.speaklater import LazyString

_LocaleSelector = Callable[[], str | Locale | None]
_TimezoneSelector = Callable[[], str | tzinfo | None]
_Number = float | Decimal | str
_Instant = date | time | float
_NumberFormat = str | numbers.NumberPattern
_DateFormats = MutableMapping[str, str | None]
_TranslationsCache = MutableMapping[
    tuple[str, tuple[str, ...], tuple[str, ...]], Translations
]


class _I18nEnvironment(Protocol):
    """Jinja adds install_gettext_callables dynamically through its i18n extension."""

    filters: MutableMapping[str, Callable[..., object]]

    def install_gettext_callables(
        self,
        *,
        gettext: Callable[[str], str],
        ngettext: Callable[[str, str, int], str],
        newstyle: bool,
        pgettext: Callable[[str, str], str],
        npgettext: Callable[[str, str, str, int], str],
    ) -> None: ...


@dataclass
class BabelConfiguration:
    """Application-specific configuration for Babel."""

    default_locale: str | Locale
    default_timezone: str
    default_domain: str
    default_directories: list[str]
    translation_directories: list[str]

    instance: "Babel"

    locale_selector: _LocaleSelector | None = None
    timezone_selector: _TimezoneSelector | None = None

    @cached_property
    def domain_instance(self) -> "Domain":
        return Domain(domain=self.default_domain)


def get_babel(app: Flask | None = None) -> "BabelConfiguration":
    app = app or current_app
    if not hasattr(app, "extensions"):
        app.extensions = {}
    return app.extensions["babel"]


class Babel:
    """Configure Flask-Babel for one or more applications.

    After you load the Flask configuration, pass the application to
    :class:`Babel` or call :meth:`init_app` on an existing instance.

    The options that :class:`Babel` shares with :meth:`init_app` provide
    defaults for each application.
    ``date_formats`` and ``configure_jinja`` apply to the entire instance.

    .. versionchanged:: 5.0
        Babel retains options even when you omit ``app``.
    """

    default_date_formats = ImmutableDict(
        {
            "time": "medium",
            "date": "medium",
            "datetime": "medium",
            "time.short": None,
            "time.medium": None,
            "time.full": None,
            "time.long": None,
            "date.short": None,
            "date.medium": None,
            "date.full": None,
            "date.long": None,
            "datetime.short": None,
            "datetime.medium": None,
            "datetime.full": None,
            "datetime.long": None,
        }
    )

    def __init__(
        self,
        app: Flask | None = None,
        date_formats: _DateFormats | None = None,
        configure_jinja: bool = True,
        default_locale: str | Locale | None = None,
        default_domain: str | None = None,
        default_translation_directories: str | None = None,
        default_timezone: str | None = None,
        locale_selector: _LocaleSelector | None = None,
        timezone_selector: _TimezoneSelector | None = None,
    ) -> None:
        self._configure_jinja = configure_jinja
        self.date_formats: _DateFormats | None = date_formats
        self._options: dict[str, Any] = {
            "default_locale": default_locale,
            "default_domain": default_domain,
            "default_translation_directories": default_translation_directories,
            "default_timezone": default_timezone,
            "locale_selector": locale_selector,
            "timezone_selector": timezone_selector,
        }

        if app is not None:
            # Preserve defaults in subclasses that override init_app().
            self.init_app(
                app,
                **{k: v for k, v in self._options.items() if v is not None},
            )

    def init_app(
        self,
        app: Flask,
        default_locale: str | Locale | None = None,
        default_domain: str | None = None,
        default_translation_directories: str | None = None,
        default_timezone: str | None = None,
        locale_selector: _LocaleSelector | None = None,
        timezone_selector: _TimezoneSelector | None = None,
    ) -> None:
        """Configure Babel for one application.

        A value of ``None`` inherits the constructor default. Flask
        configuration takes precedence over both calls.

        :param app: The application to configure
        :param default_locale: The default locale to use for this application.
                               Defaults to ``'en'``.
        :param default_domain: The default domain to use for this application.
                               Defaults to ``'messages'``.
        :param default_translation_directories: The default translation
                                                directories to use for this
                                                application. Defaults to
                                                ``'translations'``.
        :param default_timezone: The default timezone to use for this
                                 application. Defaults to ``'UTC'``.
        :param locale_selector: The function to use to select the locale
                                for a request
        :param timezone_selector: The function to use to select the
                                  timezone for a request
        """
        if not hasattr(app, "extensions"):
            app.extensions = {}

        def option(name: str, value: Any, default: Any = None) -> Any:
            if value is None:
                value = self._options[name]
            return default if value is None else value

        default_locale = option("default_locale", default_locale, "en")
        default_domain = option("default_domain", default_domain, "messages")
        default_translation_directories = option(
            "default_translation_directories",
            default_translation_directories,
            "translations",
        )
        default_timezone = option("default_timezone", default_timezone, "UTC")
        locale_selector = option("locale_selector", locale_selector)
        timezone_selector = option("timezone_selector", timezone_selector)

        directories = app.config.get(
            "BABEL_TRANSLATION_DIRECTORIES", default_translation_directories
        ).split(";")

        app.extensions["babel"] = BabelConfiguration(
            default_locale=app.config.get("BABEL_DEFAULT_LOCALE", default_locale),
            default_timezone=app.config.get("BABEL_DEFAULT_TIMEZONE", default_timezone),
            default_domain=app.config.get("BABEL_DOMAIN", default_domain),
            default_directories=directories,
            translation_directories=list(self._resolve_directories(directories, app)),
            instance=self,
            locale_selector=locale_selector,
            timezone_selector=timezone_selector,
        )

        # a mapping of Babel datetime format strings that can be modified
        # to change the defaults.  If you invoke :func:`format_datetime`
        # and do not provide any format string Flask-Babel will do the
        # following things:
        #
        # 1.   look up ``date_formats['datetime']``.  By default, ``'medium'``
        #      is returned to enforce medium length datetime formats.
        # 2.   ``date_formats['datetime.medium'] (if ``'medium'`` was
        #      returned in step one) is looked up.  If the return value
        #      is anything but `None` this is used as new format string.
        #      otherwise the default for that language is used.
        if self.date_formats is None:
            self.date_formats = self.default_date_formats.copy()

        if self._configure_jinja:
            env = cast(_I18nEnvironment, app.jinja_env)
            env.filters.update(
                datetimeformat=format_datetime,
                dateformat=format_date,
                timeformat=format_time,
                timedeltaformat=format_timedelta,
                numberformat=format_number,
                decimalformat=format_decimal,
                currencyformat=format_currency,
                percentformat=format_percent,
                scientificformat=format_scientific,
            )
            app.jinja_env.add_extension("jinja2.ext.i18n")
            env.install_gettext_callables(
                gettext=lambda s: get_translations().ugettext(s),
                ngettext=lambda s, p, n: get_translations().ungettext(s, p, n),
                newstyle=True,
                pgettext=lambda c, s: get_translations().upgettext(c, s),
                npgettext=lambda c, s, p, n: get_translations().unpgettext(c, s, p, n),
            )

    def list_translations(self) -> list[Locale]:
        """Returns a list of all the locales translations exist for. The list
        returned will be filled with actual locale objects and not just strings.

        .. note::

            The default locale will always be returned, even if no translation
            files exist for it.

        .. versionadded:: 0.6
        """
        result: list[Locale] = []

        for dirname in get_babel().translation_directories:
            if not os.path.isdir(dirname):
                continue

            for folder in os.listdir(dirname):
                locale_dir = os.path.join(dirname, folder, "LC_MESSAGES")
                if not os.path.isdir(locale_dir):
                    continue

                if any(x.endswith(".mo") for x in os.listdir(locale_dir)):
                    result.append(Locale.parse(folder))

        if self.default_locale not in result:
            result.append(self.default_locale)
        return result

    @property
    def default_locale(self) -> Locale:
        """The default locale from the configuration as an instance of a
        `babel.Locale` object.
        """
        return _parse_locale(get_babel().default_locale)

    @property
    def default_timezone(self) -> ZoneInfo:
        """The default timezone from the configuration as an instance of a
        :class:`zoneinfo.ZoneInfo` object.
        """
        return ZoneInfo(get_babel().default_timezone)

    @property
    def domain(self) -> str:
        """The message domain for the translations as a string."""
        return get_babel().default_domain

    @property
    def domain_instance(self) -> "Domain":
        """The message domain for the current application's translations."""
        return get_babel().domain_instance

    @staticmethod
    def _resolve_directories(
        directories: list[str], app: Flask | None = None
    ) -> Iterator[str]:
        for path in directories:
            if os.path.isabs(path):
                yield path
            elif app is not None:
                # We can only resolve relative paths if we have an application
                # context.
                yield os.path.join(app.root_path, path)


def get_translations() -> Translations | NullTranslations:
    """Returns the correct gettext translations that should be used for
    this request.  This will never fail and return a dummy translation
    object if used outside the request or if a translation cannot be found.
    """
    return get_domain().get_translations()


def get_locale() -> Locale:
    """Return the current locale as a `babel.Locale` object.

    :raises RuntimeError: If there is no active Flask application context.

    .. versionchanged:: 5.0
        Outside an application context, this function previously returned
        ``None``.
    """
    ctx = _get_current_context()
    if ctx is None:
        raise RuntimeError("Working outside of application context.")

    locale = ctx.babel_locale
    if locale is None:
        babel = get_babel()
        if babel.locale_selector is None:
            locale = babel.instance.default_locale
        else:
            rv = babel.locale_selector()
            if rv is None:
                locale = babel.instance.default_locale
            else:
                locale = _parse_locale(rv)
        ctx.babel_locale = locale

    return locale


def _parse_locale(locale: str | Locale) -> Locale:
    """Parse a locale name, with its components separated by either
    underscores (``pt_BR``) or hyphens (``pt-BR``).  `babel.Locale` objects
    are returned as-is.
    """
    try:
        return Locale.parse(locale)
    except ValueError:
        return Locale.parse(locale, sep="-")


def _catalog_names(locale: Locale, dirname: str, domain: str) -> list[str]:
    """Return the locale names to look for in a translation directory.

    Babel adds the script to some locales, so ``zh_TW`` becomes
    ``zh_Hant_TW``. The catalog may still use the shorter name. That name
    takes precedence over the language alone (``zh``), but not over a catalog
    with the full name.
    """
    name = str(locale)
    if not locale.script or not locale.territory:
        return [name]

    short_name = get_locale_identifier(
        (locale.language, locale.territory, None, locale.variant, locale.modifier)
    )
    try:
        if Locale.parse(short_name) != locale:
            return [name]
    except UnknownLocaleError:
        return [name]

    if os.path.isfile(os.path.join(dirname, name, "LC_MESSAGES", f"{domain}.mo")):
        return [name, short_name]
    return [short_name, name]


def get_timezone() -> tzinfo:
    """Returns the timezone that should be used for this request as
    a :class:`zoneinfo.ZoneInfo` object.  If the timezone selector returns
    a :class:`datetime.tzinfo` object instead of a timezone name, that
    object is returned as-is.

    :raises RuntimeError: If there is no active Flask application context.

    .. versionchanged:: 5.0
        Returns :class:`zoneinfo.ZoneInfo` objects instead of pytz timezones.
    """
    ctx = _get_current_context()
    if ctx is None:
        raise RuntimeError("Working outside of application context.")

    tz = ctx.babel_tzinfo
    if tz is None:
        babel = get_babel()
        if babel.timezone_selector is None:
            tz = babel.instance.default_timezone
        else:
            rv = babel.timezone_selector()
            if rv is None:
                tz = babel.instance.default_timezone
            else:
                tz = ZoneInfo(rv) if isinstance(rv, str) else rv
        ctx.babel_tzinfo = tz
    return tz


def refresh() -> None:
    """Refreshes the cached timezones and locale information.  This can
    be used to switch a translation between a request and if you want
    the changes to take place immediately, not just with the next request::

        user.timezone = request.form['timezone']
        user.locale = request.form['locale']
        refresh()
        flash(gettext('Language was changed'))

    Without that refresh, the :func:`~flask.flash` function would probably
    return English text and a now German page.
    """
    ctx = _get_current_context()
    if ctx is not None:
        ctx.babel_locale = ctx.forced_babel_locale
        ctx.babel_tzinfo = None


@contextmanager
def force_locale(locale: str | Locale) -> Generator[None, None, None]:
    """Temporarily overrides the currently selected locale.

    Sometimes it is useful to switch the current locale to different one, do
    some tasks and then revert back to the original one. For example, if the
    user uses German on the website, but you want to email them in English,
    you can use this function as a context manager::

        with force_locale('en_US'):
            send_email(gettext('Hello!'), ...)

    :param locale: The locale to temporary switch to (ex: 'en_US' or 'en-US').
    """
    ctx = _get_current_context()
    if ctx is None:
        yield
        return

    locale = _parse_locale(locale)
    original = ctx.babel_locale, ctx.forced_babel_locale

    try:
        ctx.babel_locale = ctx.forced_babel_locale = locale
        yield
    finally:
        ctx.babel_locale, ctx.forced_babel_locale = original


def _get_format(key: str, format: str | None) -> str | None:
    """A small helper for the datetime formatting functions.  Looks up
    format defaults for different kinds.
    """
    formats = get_babel().instance.date_formats
    assert formats is not None
    if format is None:
        format = formats[key]
    if format in ("short", "medium", "full", "long"):
        rv = formats[f"{key!s}.{format!s}"]
        if rv is not None:
            format = rv
    return format


def to_user_timezone(datetime: datetime) -> datetime:
    """Convert a datetime object to the user's timezone.  This automatically
    happens on all date formatting unless rebasing is disabled.  If you need
    to convert a :class:`datetime.datetime` object at any time to the user's
    timezone (as returned by :func:`get_timezone`) this function can be used.
    """
    if datetime.tzinfo is None:
        datetime = datetime.replace(tzinfo=UTC)
    return datetime.astimezone(get_timezone())


def to_utc(datetime: datetime) -> datetime:
    """Convert a datetime object to UTC and drop tzinfo.  This is the
    opposite operation to :func:`to_user_timezone`.
    """
    if datetime.tzinfo is None:
        datetime = _localize(get_timezone(), datetime)
    return datetime.astimezone(UTC).replace(tzinfo=None)


def _localize(tz: tzinfo, naive: datetime) -> datetime:
    """Attach a timezone to a naive datetime.

    A timezone selector may still return a pytz timezone, which only gives
    the correct UTC offset when attached with its ``localize()`` method.
    """
    localize = getattr(tz, "localize", None)
    if localize is not None:
        return localize(naive)
    return naive.replace(tzinfo=tz)


def format_datetime(
    datetime: _Instant | None = None, format: str | None = None, rebase: bool = True
) -> str:
    """Return a date formatted according to the given pattern.  If no
    :class:`~datetime.datetime` object is passed, the current time is
    assumed.  By default, rebasing happens, which causes the object to
    be converted to the user's timezone (as returned by
    :func:`to_user_timezone`).  This function formats both date and
    time.

    The format parameter can either be ``'short'``, ``'medium'``,
    ``'long'`` or ``'full'`` (in which case the language's default for
    that setting is used, or the default from the :attr:`Babel.date_formats`
    mapping is used) or a format string as documented by Babel.

    This function is also available in the template context as filter
    named `datetimeformat`.
    """
    format = _get_format("datetime", format)
    return _date_format(dates.format_datetime, datetime, format, rebase)


def format_date(
    date: date | float | None = None, format: str | None = None, rebase: bool = True
) -> str:
    """Return a date formatted according to the given pattern. Accepts a
    :class:`~datetime.datetime`, :class:`~datetime.date`, or Unix timestamp
    in seconds (an integer or float). If ``None`` is passed, the current
    time is assumed. Timestamps are interpreted in UTC. By default,
    rebasing happens, which causes
    the object to be converted to the user's timezone (as returned by
    :func:`to_user_timezone`).  This function only formats the date part
    of a :class:`~datetime.datetime` object.

    The format parameter can either be ``'short'``, ``'medium'``,
    ``'long'`` or ``'full'`` (in which case the language's default for
    that setting is used, or the default from the :attr:`Babel.date_formats`
    mapping is used) or a format string as documented by Babel.

    This function is also available in the template context as filter
    named `dateformat`.
    """
    if date is None and rebase:
        date = datetime.now(UTC)
    elif isinstance(date, (int, float)):
        date = datetime.fromtimestamp(date, UTC)
    if rebase and isinstance(date, datetime):
        date = to_user_timezone(date)
    format = _get_format("date", format)
    return _date_format(dates.format_date, date, format, rebase)


def format_time(
    time: time | datetime | float | None = None,
    format: str | None = None,
    rebase: bool = True,
) -> str:
    """Return a time formatted according to the given pattern.  If no
    :class:`~datetime.datetime` object is passed, the current time is
    assumed.  By default, rebasing happens, which causes the object to
    be converted to the user's timezone (as returned by
    :func:`to_user_timezone`).  This function formats both date and time.

    The format parameter can either be ``'short'``, ``'medium'``,
    ``'long'`` or ``'full'`` (in which case the language's default for
    that setting is used, or the default from the :attr:`Babel.date_formats`
    mapping is used) or a format string as documented by Babel.

    This function is also available in the template context as filter
    named `timeformat`.
    """
    format = _get_format("time", format)
    return _date_format(dates.format_time, time, format, rebase)


def format_timedelta(
    datetime_or_timedelta: datetime | timedelta | int,
    granularity: Literal[
        "year", "month", "week", "day", "hour", "minute", "second"
    ] = "second",
    add_direction: bool = False,
    threshold: float = 0.85,
) -> str:
    """Format the time between now and the given date or the given timedelta.

    Dates may be naive or timezone-aware.  Naive dates are taken to be in
    UTC.

    With ``add_direction=True``, future dates and positive timedeltas use
    wording such as "in 1 hour"; past dates and negative timedeltas use
    "1 hour ago".

    This function is also available in the template context as filter
    named `timedeltaformat`.
    """
    if isinstance(datetime_or_timedelta, datetime):
        if datetime_or_timedelta.utcoffset() is None:
            datetime_or_timedelta = datetime_or_timedelta.replace(tzinfo=UTC)
        datetime_or_timedelta = datetime_or_timedelta - datetime.now(UTC)
    return dates.format_timedelta(
        datetime_or_timedelta,
        granularity,
        threshold=threshold,
        add_direction=add_direction,
        locale=get_locale(),
    )


def _date_format(
    formatter: Callable[..., str],
    obj: _Instant | None,
    format: str | None,
    rebase: bool,
    **extra: object,
) -> str:
    """Internal helper that formats the date."""
    locale = get_locale()
    extra = {}
    if formatter is not dates.format_date and rebase:
        extra["tzinfo"] = get_timezone()
    return formatter(obj, format, locale=locale, **extra)


def format_number(number: _Number) -> str:
    """Return the given number formatted for the locale in request

    :param number: the number to format
    :return: the formatted number
    :rtype: unicode
    """
    locale = get_locale()
    return numbers.format_decimal(number, locale=locale)


def format_decimal(
    number: _Number,
    format: _NumberFormat | None = None,
    decimal_quantization: bool = True,
    group_separator: bool = True,
) -> str:
    """Return the given decimal number formatted for the locale in the request.

    :param number: the number to format
    :param format: the format to use
    :param decimal_quantization: Truncate and round high-precision numbers to
                                 the format pattern. Defaults to `True`.
    :param group_separator: Boolean to switch group separator on/off in a
                            locale's number format.
    :return: the formatted number
    :rtype: unicode
    """
    locale = get_locale()
    return numbers.format_decimal(
        number,
        format=format,
        locale=locale,
        decimal_quantization=decimal_quantization,
        group_separator=group_separator,
    )


def format_currency(
    number: _Number,
    currency: str,
    format: _NumberFormat | None = None,
    currency_digits: bool = True,
    format_type: Literal["standard", "accounting", "name"] = "standard",
    decimal_quantization: bool = True,
    group_separator: bool = True,
) -> str:
    """Return the given number formatted for the locale in the request.

    :param number: the number to format
    :param currency: the currency code
    :param format: the format to use
    :param currency_digits: use the currency’s number of decimal digits
                            [default: True]
    :param format_type: the currency format type to use
                        [default: standard]
    :param decimal_quantization: Truncate and round high-precision numbers to
                                 the format pattern. Defaults to `True`.
    :param group_separator: Boolean to switch group separator on/off in a
                            locale's number format.
    :return: the formatted number
    :rtype: unicode
    """
    locale = get_locale()
    return numbers.format_currency(
        number,
        currency,
        format=format,
        locale=locale,
        currency_digits=currency_digits,
        format_type=format_type,
        decimal_quantization=decimal_quantization,
        group_separator=group_separator,
    )


def format_percent(
    number: _Number,
    format: _NumberFormat | None = None,
    decimal_quantization: bool = True,
    group_separator: bool = True,
) -> str:
    """Return formatted percent value for the locale in the request.

    :param number: the number to format
    :param format: the format to use
    :param decimal_quantization: Truncate and round high-precision numbers to
                                 the format pattern. Defaults to `True`.
    :param group_separator: Boolean to switch group separator on/off in a
                            locale's number format.
    :return: the formatted percent number
    :rtype: unicode
    """
    locale = get_locale()
    return numbers.format_percent(
        number,
        format=format,
        locale=locale,
        decimal_quantization=decimal_quantization,
        group_separator=group_separator,
    )


def format_scientific(
    number: _Number,
    format: _NumberFormat | None = None,
    decimal_quantization: bool = True,
) -> str:
    """Return value formatted in scientific notation for the locale in request

    :param number: the number to format
    :param format: the format to use
    :param decimal_quantization: Truncate and round high-precision numbers to
                                 the format pattern. Defaults to `True`.
    :return: the formatted percent number
    :rtype: unicode
    """
    locale = get_locale()
    return numbers.format_scientific(
        number, format=format, locale=locale, decimal_quantization=decimal_quantization
    )


class Domain:
    """Load translations from one or more directories.

    Pass a semicolon-separated string or an iterable of paths to
    ``translation_directories``. If you omit it or pass ``None``, the
    domain uses the current application's directories.

    By default, each directory uses the ``messages`` domain. To specify
    a different domain for each directory, pass a semicolon-separated
    string in the same order as the directories::

        from flask_babel import Domain

        domain = Domain(
            translation_directories="/app/translations;/plugin/translations",
            domain="messages;myapp",
        )

    .. versionchanged:: 5.1
        The constructor splits strings at semicolons and copies other
        iterables into a list. For a path that contains a literal semicolon,
        pass the path as an element of a list.
    """

    def __init__(
        self,
        translation_directories: str | Iterable[str] | None = None,
        domain: str = "messages",
    ) -> None:
        if isinstance(translation_directories, str):
            translation_directories = translation_directories.split(";")
        elif translation_directories is not None:
            translation_directories = list(translation_directories)
        self._translation_directories = translation_directories

        self.domain: list[str] = domain.split(";")

        self.cache: _TranslationsCache = {}

    def __repr__(self) -> str:
        return f"<Domain({self._translation_directories!r}, {self.domain!r})>"

    @property
    def translation_directories(self) -> Iterable[str]:
        if self._translation_directories is not None:
            return self._translation_directories
        return get_babel().translation_directories

    def as_default(self) -> None:
        """Set this domain as default for the current request"""
        ctx = _get_current_context()

        if ctx is None:
            raise RuntimeError("No request context")

        ctx.babel_domain = self

    def get_translations_cache(self, ctx: object) -> _TranslationsCache:
        """Returns dictionary-like object for translation caching"""
        return self.cache

    def get_translations(self) -> Translations | NullTranslations:
        ctx = _get_current_context()

        if ctx is None:
            return support.NullTranslations()

        cache = self.get_translations_cache(ctx)
        locale = get_locale()
        directories = tuple(self.translation_directories)
        cache_key = (str(locale), tuple(self.domain), directories)
        try:
            return cache[cache_key]
        except KeyError:
            translations = support.Translations()

            for index, dirname in enumerate(directories):
                domain = self.domain[0] if len(self.domain) == 1 else self.domain[index]

                names = _catalog_names(locale, dirname, domain)
                catalog = support.Translations.load(dirname, names, domain)
                if not isinstance(catalog, Translations):
                    continue
                translations.merge(catalog)
                # FIXME: Workaround for merge() being really, really stupid. It
                # does not copy _info, plural(), or any other instance variables
                # populated by GNUTranslations. We probably want to stop using
                # `support.Translations.merge` entirely.
                if catalog.info() and hasattr(catalog, "plural"):
                    translations.plural = catalog.plural

            cache[cache_key] = translations
            return translations

    def gettext(self, string: str, **variables: object) -> str:
        """Translates a string with the current locale and passes in the
        given keyword arguments as mapping to a string formatting string.

        ::

            gettext('Hello World!')
            gettext('Hello %(name)s!', name='World')
        """
        t = self.get_translations()
        s = t.ugettext(string)
        return s if not variables else s % variables

    def ngettext(
        self, singular: str, plural: str, num: int, **variables: object
    ) -> str:
        """Translates a string with the current locale and passes in the
        given keyword arguments as mapping to a string formatting string.
        The `num` parameter is used to dispatch between singular and various
        plural forms of the message.  It is available in the format string
        as ``%(num)d`` or ``%(num)s``.  The source language should be
        English or a similar language which only has one plural form.

        ::

            ngettext('%(num)d Apple', '%(num)d Apples', num=len(apples))
        """
        variables.setdefault("num", num)
        t = self.get_translations()
        s = t.ungettext(singular, plural, num)
        return s if not variables else s % variables

    def pgettext(self, context: str, string: str, **variables: object) -> str:
        """Like :func:`gettext` but with a context.

        .. versionadded:: 0.7
        """
        t = self.get_translations()
        s = t.upgettext(context, string)
        return s if not variables else s % variables

    def npgettext(
        self, context: str, singular: str, plural: str, num: int, **variables: object
    ) -> str:
        """Like :func:`ngettext` but with a context.

        .. versionadded:: 0.7
        """
        variables.setdefault("num", num)
        t = self.get_translations()
        s = t.unpgettext(context, singular, plural, num)
        return s if not variables else s % variables

    def lazy_gettext(self, string: str, **variables: object) -> LazyString:
        """Like :func:`gettext` but the string returned is lazy which means
        it will be translated when it is used as an actual string.

        Example::

            hello = lazy_gettext('Hello World')

            @app.route('/')
            def index():
                return str(hello)
        """
        return LazyString(self.gettext, string, **variables)

    def lazy_ngettext(
        self, singular: str, plural: str, num: int, **variables: object
    ) -> LazyString:
        """Like :func:`ngettext` but the string returned is lazy which means
        it will be translated when it is used as an actual string.

        Example::

            apples = lazy_ngettext(
                '%(num)d Apple',
                '%(num)d Apples',
                num=len(apples)
            )

            @app.route('/')
            def index():
                return str(apples)
        """
        return LazyString(self.ngettext, singular, plural, num, **variables)

    def lazy_pgettext(
        self, context: str, string: str, **variables: object
    ) -> LazyString:
        """Like :func:`pgettext` but the string returned is lazy which means
        it will be translated when it is used as an actual string.

        .. versionadded:: 0.7
        """
        return LazyString(self.pgettext, context, string, **variables)


@dataclass(slots=True)
class _BabelContext:
    babel_locale: Locale | None = None
    forced_babel_locale: Locale | None = None
    babel_tzinfo: tzinfo | None = None
    babel_domain: Domain | None = None


def _get_current_context() -> _BabelContext | None:
    if not g:
        return None

    if not hasattr(g, "_flask_babel"):
        g._flask_babel = _BabelContext()

    return g._flask_babel


def get_domain() -> Domain:
    ctx = _get_current_context()
    if ctx is None:
        # this will use NullTranslations
        return Domain()

    if ctx.babel_domain is None:
        ctx.babel_domain = get_babel().instance.domain_instance
    return ctx.babel_domain


# Create shortcuts for the default Flask domain
def gettext(string: str, **variables: object) -> str:
    return get_domain().gettext(string, **variables)


_ = gettext


def ngettext(singular: str, plural: str, num: int, **variables: object) -> str:
    return get_domain().ngettext(singular, plural, num, **variables)


def pgettext(context: str, string: str, **variables: object) -> str:
    return get_domain().pgettext(context, string, **variables)


def npgettext(
    context: str, singular: str, plural: str, num: int, **variables: object
) -> str:
    return get_domain().npgettext(context, singular, plural, num, **variables)


def lazy_gettext(*args: object, **kwargs: object) -> LazyString:
    return LazyString(gettext, *args, **kwargs)


def lazy_pgettext(*args: object, **kwargs: object) -> LazyString:
    return LazyString(pgettext, *args, **kwargs)


def lazy_ngettext(*args: object, **kwargs: object) -> LazyString:
    return LazyString(ngettext, *args, **kwargs)


def lazy_npgettext(*args: object, **kwargs: object) -> LazyString:
    return LazyString(npgettext, *args, **kwargs)
