from decimal import Decimal

import flask

import flask_babel as babel
from flask_babel import get_babel


def test_basics():
    app = flask.Flask(__name__)
    babel.Babel(app)
    n = 1099

    with app.test_request_context():
        assert babel.format_number(n) == "1,099"
        assert babel.format_decimal(Decimal("1010.99")) == "1,010.99"
        assert babel.format_currency(n, "USD") == "$1,099.00"
        assert babel.format_percent(0.19) == "19%"
        assert babel.format_scientific(10000) == "1E4"


def test_decimal_quantization():
    """
    Ensure high-precision numbers are only truncated to the format pattern
    when `decimal_quantization` is enabled, which is the default.
    """
    app = flask.Flask(__name__)
    babel.Babel(app)
    n = Decimal("1234.5678")

    with app.test_request_context():
        assert babel.format_decimal(n) == "1,234.568"
        assert babel.format_decimal(n, decimal_quantization=False) == "1,234.5678"

        assert babel.format_currency(n, "USD") == "$1,234.57"
        assert (
            babel.format_currency(n, "USD", decimal_quantization=False) == "$1,234.5678"
        )

        assert babel.format_percent(Decimal("12.34567")) == "1,235%"
        assert (
            babel.format_percent(Decimal("12.34567"), decimal_quantization=False)
            == "1,234.567%"
        )

        assert babel.format_scientific(n, "0.##E0") == "1.23E3"
        assert (
            babel.format_scientific(n, "0.##E0", decimal_quantization=False)
            == "1.2345678E3"
        )


def test_group_separator():
    """
    Ensure the locale's group separator can be switched off, and that it is
    used by default.
    """
    app = flask.Flask(__name__)
    babel.Babel(app)
    n = Decimal("1234.5678")

    with app.test_request_context():
        assert babel.format_decimal(n) == "1,234.568"
        assert babel.format_decimal(n, group_separator=False) == "1234.568"

        assert babel.format_currency(n, "USD") == "$1,234.57"
        assert babel.format_currency(n, "USD", group_separator=False) == "$1234.57"

        assert babel.format_percent(Decimal("12.34567")) == "1,235%"
        assert (
            babel.format_percent(Decimal("12.34567"), group_separator=False) == "1235%"
        )

    get_babel(app).default_locale = "de_DE"
    with app.test_request_context():
        assert babel.format_decimal(n) == "1.234,568"
        assert babel.format_decimal(n, group_separator=False) == "1234,568"
        assert (
            babel.format_decimal(n, decimal_quantization=False, group_separator=False)
            == "1234,5678"
        )


def test_number_format_options_in_templates():
    """
    Ensure the number formatting options can be passed to the template
    filters.
    """
    app = flask.Flask(__name__)
    babel.Babel(app)
    n = Decimal("1234.5678")

    def render(expression: str) -> str:
        return flask.render_template_string("{{ " + expression + " }}", n=n)

    with app.test_request_context():
        assert render("n|decimalformat(group_separator=False)") == "1234.568"
        assert render("n|decimalformat(decimal_quantization=False)") == "1,234.5678"
        assert render("n|currencyformat('USD', group_separator=False)") == "$1234.57"
        assert (
            render("n|currencyformat('USD', decimal_quantization=False)")
            == "$1,234.5678"
        )
        assert render("n|percentformat(group_separator=False)") == "123457%"
        assert (
            render("n|scientificformat('0.##E0', decimal_quantization=False)")
            == "1.2345678E3"
        )
