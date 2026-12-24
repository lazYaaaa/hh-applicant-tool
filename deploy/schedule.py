import os
import fcntl
import json
import random
import re
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import subprocess
import sys
import time
import tomllib
from pathlib import Path

profile = os.environ["HH_PROFILE_ID"]
config = Path("/config") / profile / "config.toml"
schedule = Path("/settings") / f"{profile}.toml"


class WindowClosed(Exception):
    pass


class Timing:
    def __init__(self, job):
        try:
            self.zone = ZoneInfo(job.get("timezone", "Europe/Moscow"))
        except (ZoneInfoNotFoundError, TypeError) as error:
            raise ValueError("Проверьте timezone") from error
        self.days = job.get("weekdays", [1, 2, 3, 4, 5])
        if not isinstance(self.days, list) or not self.days or any(
            type(day) is not int or not 1 <= day <= 7 for day in self.days
        ):
            raise ValueError("weekdays: укажите номера дней от 1 до 7")
        windows = job.get("windows", ["09:00-13:00", "15:00-18:00"])
        if not isinstance(windows, list) or not windows:
            raise ValueError("Заполните windows")
        self.windows = []
        clock = r"(?:[01]\d|2[0-3]):[0-5]\d"
        for value in windows:
            if not isinstance(value, str) or not re.fullmatch(f"{clock}-({clock}|24:00)", value):
                raise ValueError("Окно должно иметь вид 09:00-13:00")
            start, end = value.split("-")
            if start >= end:
                raise ValueError("Конец окна должен быть позже начала")
            self.windows.append((start, end))
        self.limit = job.get("daily_limit", 20)
        self.low = job.get("delay_min_seconds", 90)
        self.high = job.get("delay_max_seconds", 240)
        if any(type(n) is not int or n < 1 for n in (self.limit, self.low, self.high)) or self.low > self.high:
            raise ValueError("Проверьте daily_limit и диапазон delay_min_seconds / delay_max_seconds")
        self.path = config.with_name("schedule-state.json")

    def active(self, now):
        clock = now.strftime("%H:%M")
        return now.isoweekday() in self.days and any(a <= clock < b for a, b in self.windows)

    def state(self, now):
        day = now.date().isoformat()
        data = json.loads(self.path.read_text()) if self.path.exists() else {}
        if data.get("date") != day:
            data.update(date=day, count=0)
        return data

    def reserve(self):
        # Serialize the daily counter and next permitted send across container restarts.
        with self.path.with_suffix(".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            while True:
                now = datetime.now(self.zone)
                data = self.state(now)
                if not self.active(now) or data["count"] >= self.limit:
                    raise WindowClosed
                delay = data.get("next", 0) - now.timestamp()
                if delay <= 0:
                    break
                time.sleep(min(delay, 10))
            data["count"] += 1
            pause = random.randint(self.low, self.high)
            data["next"] = now.timestamp() + pause
            temp = self.path.with_suffix(".tmp")
            temp.write_text(json.dumps(data))
            temp.replace(self.path)
            print(f"Попытка {data['count']}/{self.limit}. Следующая отправка не раньше чем через {pause} с.")


def run(preview):
    job = tomllib.loads(schedule.read_text(encoding="utf-8-sig"))
    timing = Timing(job)
    now = datetime.now(timing.zone)
    if not preview and (not timing.active(now) or timing.state(now)["count"] >= timing.limit):
        return 30
    for key in ("resume_id", "search"):
        if not isinstance(job.get(key), str) or not job[key].strip():
            raise ValueError(f"Заполните {key} в {schedule.name}")
    for key in ("interval_minutes", "max_responses"):
        if type(job.get(key)) is not int or job[key] < 1:
            raise ValueError(f"Проверьте {key} в {schedule.name}")
    with config.open("rb") as stream:
        letter = tomllib.load(stream).get("general", {}).get("cover_letter", "")
    if not letter.strip():
        raise ValueError("Сохраните письмо в general.cover_letter этого профиля")
    args = [
        sys.executable, "/cli.py", "--profile", profile, "-v", "--no-use-ai",
        "apply-vacancies", "--resume-id=" + job["resume_id"].strip(),
        "--search=" + job["search"].strip(), "--max-responses", str(job["max_responses"]),
        "--total-pages", "1", "--no-send-email",
    ]
    args.append("--no-skip-tests" if job.get("answer_questions") is True else "--skip-tests")
    if job.get("excluded_filter"):
        args.append("--excluded-filter=" + job["excluded_filter"])
    if preview:
        args.append("--dry-run")
    print(profile, job["search"], "предпросмотр" if preview else "отправка")
    subprocess.run(args, check=True, stdin=subprocess.DEVNULL, env=dict(os.environ, HH_SCHEDULED="1"))
    return job["interval_minutes"] * 60


if __name__ == "__main__":
    preview = sys.argv[1:] == ["preview"]
    if not preview and sys.argv[1:] != ["run"]:
        raise SystemExit("Используйте preview или run")
    while True:
        try:
            delay = run(preview)
        except (ValueError, OSError, subprocess.CalledProcessError) as error:
            if preview:
                raise SystemExit(str(error))
            print(error)
            delay = 3600
        if preview:
            break
        time.sleep(delay)
