import datetime as dt

from gaian_calendar import GaianDate

from gaiad.cli import main

MONTHS = ("Sagittarius Capricorn Aquarius Pisces Aries Taurus Gemini Cancer Leo Virgo Libra Scorpi Ophiuchus Horus").split()


def test_every_day_for_forty_years():
    day = dt.date(2000, 1, 1)
    while day < dt.date(2040, 1, 1):
        year, week, weekday = day.isocalendar()
        n = (week - 1) * 7 + weekday
        g = GaianDate.from_gregorian(day)
        assert (g.year, g.month, g.day) == (year + 10000, (n - 1) // 28 + 1, (n - 1) % 28 + 1), day
        assert g.month_name.startswith(MONTHS[g.month - 1]) and g.weekday_name == day.strftime("%A")
        day += dt.timedelta(days=1)


def test_command_prints_today(capsys):
    before = GaianDate.today()
    main(["date"])
    text = capsys.readouterr().out.strip()
    assert text in {d.format("WWWW, MMMM d, yyyy GE") for d in (before, GaianDate.today())}
