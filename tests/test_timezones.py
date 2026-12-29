from datetime import datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo

import flask
import pytest

import flask_babel as babel


class LocalizingTimezone(tzinfo):
    """
    Behaves like a pytz timezone. Attaching it directly to a datetime gives
    the wrong UTC offset, so ``localize()`` has to be used instead.
    """

    def utcoffset(self, dt: datetime | None):
        return timedelta(minutes=65)

    def dst(self, dt: datetime | None):
        return timedelta(0)

    def tzname(self, dt: datetime | None):
        return "LMT"

    def localize(self, dt: datetime):
        return dt.replace(tzinfo=ZoneInfo("Europe/Vienna"))


def test_default_timezone():
    app = flask.Flask(__name__)
    b = babel.Babel(app, default_timezone="Europe/Vienna")

    with app.test_request_context():
        assert b.default_timezone == ZoneInfo("Europe/Vienna")
        assert babel.get_timezone() == ZoneInfo("Europe/Vienna")


def test_unknown_default_timezone():
    app = flask.Flask(__name__)
    babel.Babel(app, default_timezone="Europe/Atlantis")

    with app.test_request_context(), pytest.raises(KeyError):
        babel.get_timezone()


@pytest.mark.parametrize(
    "selected, expected",
    [
        ("Europe/Vienna", ZoneInfo("Europe/Vienna")),
        (ZoneInfo("Europe/Vienna"), ZoneInfo("Europe/Vienna")),
        (timezone(timedelta(hours=2)), timezone(timedelta(hours=2))),
        (None, ZoneInfo("America/Los_Angeles")),
    ],
)
def test_timezone_selector(selected: str | tzinfo | None, expected: tzinfo):
    app = flask.Flask(__name__)
    babel.Babel(
        app,
        default_timezone="America/Los_Angeles",
        timezone_selector=lambda: selected,
    )

    with app.test_request_context():
        assert babel.get_timezone() == expected


@pytest.mark.parametrize(
    "selected", ["Europe/Vienna", ZoneInfo("Europe/Vienna")], ids=["name", "ZoneInfo"]
)
def test_to_user_timezone(selected: str | ZoneInfo):
    app = flask.Flask(__name__)
    babel.Babel(app, timezone_selector=lambda: selected)
    vienna = ZoneInfo("Europe/Vienna")

    with app.test_request_context():
        # Naive datetimes are taken to be UTC.
        winter = babel.to_user_timezone(datetime(2010, 1, 12, 13, 46))
        assert winter == datetime(2010, 1, 12, 14, 46, tzinfo=vienna)
        assert winter.utcoffset() == timedelta(hours=1)

        summer = babel.to_user_timezone(datetime(2010, 7, 12, 13, 46))
        assert summer == datetime(2010, 7, 12, 15, 46, tzinfo=vienna)
        assert summer.utcoffset() == timedelta(hours=2)

        # Aware datetimes are converted from their own timezone.
        tokyo = datetime(2010, 7, 12, 22, 46, tzinfo=ZoneInfo("Asia/Tokyo"))
        converted = babel.to_user_timezone(tokyo)
        assert converted.replace(tzinfo=None) == datetime(2010, 7, 12, 15, 46)
        assert converted.utcoffset() == timedelta(hours=2)


@pytest.mark.parametrize(
    "selected", ["Europe/Vienna", ZoneInfo("Europe/Vienna")], ids=["name", "ZoneInfo"]
)
def test_to_utc(selected: str | ZoneInfo):
    app = flask.Flask(__name__)
    babel.Babel(app, timezone_selector=lambda: selected)

    with app.test_request_context():
        # Naive datetimes are taken to be in the user's timezone.
        assert babel.to_utc(datetime(2010, 1, 12, 14, 46)) == datetime(
            2010, 1, 12, 13, 46
        )
        assert babel.to_utc(datetime(2010, 7, 12, 15, 46)) == datetime(
            2010, 7, 12, 13, 46
        )

        # Aware datetimes are converted from their own timezone.
        tokyo = datetime(2010, 7, 12, 22, 46, tzinfo=ZoneInfo("Asia/Tokyo"))
        assert babel.to_utc(tokyo) == datetime(2010, 7, 12, 13, 46)

        # The result is always naive.
        assert babel.to_utc(tokyo).tzinfo is None


def test_to_utc_round_trip():
    app = flask.Flask(__name__)
    babel.Babel(app, default_timezone="America/Los_Angeles")
    d = datetime(2010, 7, 12, 13, 46)

    with app.test_request_context():
        assert babel.to_utc(babel.to_user_timezone(d)) == d


def test_to_utc_ambiguous_time():
    """
    Clocks in Vienna went back from 03:00 to 02:00 on 2010-10-31, so 02:30
    happened twice. ``fold`` picks which one is meant.
    """
    app = flask.Flask(__name__)
    babel.Babel(app, default_timezone="Europe/Vienna")
    ambiguous = datetime(2010, 10, 31, 2, 30)

    with app.test_request_context():
        assert babel.to_utc(ambiguous) == datetime(2010, 10, 31, 0, 30)
        assert babel.to_utc(ambiguous.replace(fold=1)) == datetime(2010, 10, 31, 1, 30)


def test_to_utc_with_localizing_timezone():
    """
    Timezone selectors may return timezones from pytz, which need to be
    attached to a naive datetime with ``localize()``.
    """
    app = flask.Flask(__name__)
    babel.Babel(app, timezone_selector=LocalizingTimezone)

    with app.test_request_context():
        assert babel.to_utc(datetime(2010, 7, 12, 15, 46)) == datetime(
            2010, 7, 12, 13, 46
        )


class OffsetlessTimezone(tzinfo):
    def utcoffset(self, dt: datetime | None) -> None:
        return None


@pytest.mark.parametrize("zone", ["Asia/Tokyo", "America/Los_Angeles"])
def test_datetime_without_utc_offset_is_naive(zone: str):
    app = flask.Flask(__name__)
    babel.Babel(app, default_timezone=zone)
    naive = datetime(2024, 1, 1, 1, 30)
    offsetless = naive.replace(tzinfo=OffsetlessTimezone())

    with app.test_request_context():
        assert babel.to_utc(offsetless) == babel.to_utc(naive)
        assert babel.to_user_timezone(offsetless) == babel.to_user_timezone(naive)
