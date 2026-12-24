import os
import subprocess
import sys
import time
import tomllib
from pathlib import Path

profile = os.environ["HH_PROFILE_ID"]
config = Path("/config") / profile / "config.toml"
schedule = Path("/settings") / f"{profile}.toml"


def run(preview):
    job = tomllib.loads(schedule.read_text(encoding="utf-8-sig"))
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
