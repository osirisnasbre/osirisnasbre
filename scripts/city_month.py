"""Supply the upstream Skyline renderer with deduplicated profile commits."""
from datetime import timedelta
import json
from pathlib import Path
import subprocess


def render(daily, today, light, mobile):
    first = today - timedelta(days=364)
    counts = sorted(n for day, n in daily.items() if first <= day <= today and n)
    weeks = []
    for offset in range(365):
        day = first + timedelta(days=offset)
        if not weeks or day.weekday() == 6:
            weeks.append([])
        count = daily.get(day, 0)
        level = 0 if not count else 1 + sum(
            count > counts[(len(counts) * i - 1) // 4] for i in range(1, 4))
        weeks[-1].append(dict(Date=f"{day}T00:00:00Z", Count=count, Level=level))
    calendar = dict(Login="osirisnasbre", Total=sum(counts), Weeks=weeks)
    return subprocess.check_output(
        ["go", "run", "."], cwd=Path(__file__).with_name("skyline"),
        input=json.dumps(dict(Calendar=calendar, Light=light)), text=True, timeout=90)
