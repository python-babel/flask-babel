import datetime as dt
import warnings
from datetime import UTC, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import flask
import pytest
from typing_extensions import override

import flask_babel as babel
from flask_babel import get_babel


@pytest.fixture
def fixed_datetime(monkeypatch: pytest.MonkeyPatch) -> type[datetime]:
    """
    Freeze the current time, as seen by Flask-Babel, at 12:00 UTC on
    2026-01-01. Returns the datetime class to build test values with.
    """

    class FixedDatetime(datetime):
        @classmethod
        @override
        def now(cls, tz: dt.tzinfo | None = None):
            return cls(2026, 1, 1, 12, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(babel, "datetime", FixedDatetime)
    return FixedDatetime


@pytest.mark.parametrize("hours, expected", [(-1, "1 hour ago"), (1, "in 1 hour")])
@pytest.mark.parametrize("use_datetime", [True, False])
def test_timedelta_direction(
    fixed_datetime: type[datetime], hours: int, expected: str, use_datetime: bool
):
    app = flask.Flask(__name__)
    babel.Babel(app)
    value = timedelta(hours=hours)
    if use_datetime:
        value = fixed_datetime(2026, 1, 1, 12 + hours)

    with app.test_request_context():
        assert babel.format_timedelta(value, add_direction=True) == expected
        assert (
            flask.render_template_string(
                "{{ value|timedeltaformat(add_direction=True) }}", value=value
            )
            == expected
        )
        assert babel.format_timedelta(value) == "1 hour"


@pytest.mark.parametrize(
    "hour, minute, tzinfo",
    [
        (11, 0, None),
        (11, 0, UTC),
        (20, 0, ZoneInfo("Asia/Tokyo")),
        (3, 0, ZoneInfo("America/Los_Angeles")),
        (16, 30, timezone(timedelta(hours=5, minutes=30))),
    ],
    ids=["naive", "UTC", "Asia/Tokyo", "America/Los_Angeles", "+05:30"],
)
def test_timedelta_from_aware_datetime(
    fixed_datetime: type[datetime], hour: int, minute: int, tzinfo: dt.tzinfo | None
):
    """
    Ensure timezone-aware datetimes are compared with the current time as
    the same instant, whichever timezone they are in, and that naive
    datetimes are taken to be in UTC rather than the user's timezone.
    """
    app = flask.Flask(__name__)
    babel.Babel(app, default_timezone="Asia/Tokyo")
    an_hour_ago = fixed_datetime(2026, 1, 1, hour, minute, tzinfo=tzinfo)

    with app.test_request_context():
        assert babel.format_timedelta(an_hour_ago) == "1 hour"
        assert babel.format_timedelta(an_hour_ago, add_direction=True) == "1 hour ago"
        assert (
            flask.render_template_string(
                "{{ value|timedeltaformat(add_direction=True) }}", value=an_hour_ago
            )
            == "1 hour ago"
        )


@pytest.mark.parametrize("aware", [True, False])
def test_timedelta_from_current_time(aware: bool):
    """
    Ensure datetimes are compared with the real current time, without
    raising any warnings.
    """
    app = flask.Flask(__name__)
    babel.Babel(app)
    an_hour_ago = datetime.now(UTC) - timedelta(hours=1)
    if not aware:
        an_hour_ago = an_hour_ago.replace(tzinfo=None)

    with app.test_request_context(), warnings.catch_warnings():
        warnings.simplefilter("error")
        assert babel.format_timedelta(an_hour_ago, add_direction=True) == "1 hour ago"


@pytest.mark.parametrize(
    "timezone_name, expected",
    [("UTC", "2026-01-01"), ("Pacific/Kiritimati", "2026-01-02")],
)
def test_current_date_in_user_timezone(
    fixed_datetime: type[datetime], timezone_name: str, expected: str
):
    app = flask.Flask(__name__)
    babel.Babel(app, default_timezone=timezone_name)

    with app.test_request_context():
        assert babel.format_date(format="yyyy-MM-dd") == expected
        assert (
            flask.render_template_string('{{ none|dateformat("yyyy-MM-dd") }}')
            == expected
        )


def test_basics():
    app = flask.Flask(__name__)
    babel.Babel(app)
    d = datetime(2010, 4, 12, 13, 46)
    delta = timedelta(days=6)

    with app.test_request_context():
        assert babel.format_datetime(d) == "Apr 12, 2010, 1:46:00\u202fPM"
        assert babel.format_date(d) == "Apr 12, 2010"
        assert babel.format_time(d) == "1:46:00\u202fPM"
        assert babel.format_timedelta(delta) == "1 week"
        assert babel.format_timedelta(delta, threshold=1) == "6 days"

    with app.test_request_context():
        get_babel(app).default_timezone = "Europe/Vienna"
        assert babel.format_datetime(d) == "Apr 12, 2010, 3:46:00\u202fPM"
        assert babel.format_date(d) == "Apr 12, 2010"
        assert babel.format_time(d) == "3:46:00\u202fPM"

    with app.test_request_context():
        get_babel(app).default_locale = "de_DE"
        assert babel.format_datetime(d, "long") == "12. April 2010, 15:46:00 MESZ"


def test_custom_formats():
    app = flask.Flask(__name__)
    app.config.update(
        BABEL_DEFAULT_LOCALE="en_US", BABEL_DEFAULT_TIMEZONE="Pacific/Johnston"
    )
    b = babel.Babel(app)
    assert b.date_formats is not None
    b.date_formats["datetime"] = "long"
    b.date_formats["datetime.long"] = "MMMM d, yyyy h:mm:ss a"
    d = datetime(2010, 4, 12, 13, 46)

    with app.test_request_context():
        assert babel.format_datetime(d) == "April 12, 2010 3:46:00 AM"


def test_custom_locale_selector():
    app = flask.Flask(__name__)
    babel.Babel(app)
    d = datetime(2010, 4, 12, 13, 46)

    the_timezone = "UTC"
    the_locale = "en_US"

    def select_locale():
        return the_locale

    def select_timezone():
        return the_timezone

    get_babel(app).locale_selector = select_locale
    get_babel(app).timezone_selector = select_timezone

    with app.test_request_context():
        assert babel.format_datetime(d) == "Apr 12, 2010, 1:46:00\u202fPM"

    the_locale = "de_DE"
    the_timezone = "Europe/Vienna"

    with app.test_request_context():
        assert babel.format_datetime(d) == "12.04.2010, 15:46:00"


def test_refreshing():
    app = flask.Flask(__name__)
    babel.Babel(app)
    d = datetime(2010, 4, 12, 13, 46)
    with app.test_request_context():
        assert babel.format_datetime(d) == "Apr 12, 2010, 1:46:00\u202fPM"
        get_babel(app).default_timezone = "Europe/Vienna"
        babel.refresh()
        assert babel.format_datetime(d) == "Apr 12, 2010, 3:46:00\u202fPM"
