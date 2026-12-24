# gaiad

Tools for the [Gaiad](https://order.life) and the Gaian calendar.

This is an early release. The command prints today's date:

```
pip install gaiad
gaiad date
```

`gaiad date` prints today's date in the Gaian calendar, by your computer's clock.

The calendar itself is `gaiad.calendar`. It replaces the GaianCalendar package, which is deprecated.

```python
import datetime
from gaiad.calendar import GaianDate

str(GaianDate.from_gregorian(datetime.date(2026, 11, 4)))   # 'Scorpio 3, 12026 GE'
GaianDate.parse("Capricorn 28, 12027").to_gregorian()       # datetime.date(2027, 2, 28)
```
