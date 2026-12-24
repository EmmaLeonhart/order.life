import datetime as dt

from gaiad.calendar import GaianDate, GaianMonth
from gaiad.cli import main

MONTHS = ("Sagittarius Capricorn Aquarius Pisces Aries Taurus Gemini Cancer Leo Virgo Libra Scorpio Ophiuchus Horus").split()


def test_every_day_for_forty_years():
    day = dt.date(2000, 1, 1)
    while day < dt.date(2040, 1, 1):
        year, week, weekday = day.isocalendar()
        n = (week - 1) * 7 + weekday
        g = GaianDate.from_gregorian(day)
        assert (g.year, g.month, g.day) == (year + 10000, (n - 1) // 28 + 1, (n - 1) % 28 + 1), day
        assert g.month_name == MONTHS[g.month - 1] and g.to_gregorian() == day and g.weekday_name == day.strftime("%A")
        day += dt.timedelta(days=1)


def test_command_prints_today(capsys):
    before = GaianDate.today()
    main(["date"])
    text = capsys.readouterr().out.strip()
    assert text in {d.format("WWWW, MMMM d, yyyy GE") for d in (before, GaianDate.today())}


def test_the_twelfth_month_is_scorpio():
    d = GaianDate(12026, 12, 3)
    assert str(d) == "Scorpio 3, 12026 GE" and GaianMonth.SCORPIO.name == "Scorpio"
    for text in ("Scorpio 3, 12026 GE", "Sco 3, 12026", "Scorpius 3, 12026", "12026-12-03"):
        assert GaianDate.parse(text) == d
