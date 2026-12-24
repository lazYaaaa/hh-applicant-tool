import os
import fcntl
import re
import tomllib
import sys
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from PIL import Image
from hh_applicant_tool.tool import HHApplicantTool


class DockerTool(HHApplicantTool):
    def _prompt_captcha_in_terminal(self, image_data):
        path = Path("/captcha") / f"hh-{uuid4().hex[:8]}.png"
        try:
            with Image.open(BytesIO(image_data)) as image:
                image.save(path, format="PNG")
            print(f"Откройте в папке проекта файл captcha/{path.name}")
            return input("Введите текст с картинки: ").strip()
        finally:
            path.unlink(missing_ok=True)


def targeted(tool, command, args):
    folder = tool.config_dir_path
    folder.mkdir(parents=True, exist_ok=True)
    if command == "save-letter":
        letter = sys.stdin.buffer.read().decode("utf-8-sig").strip()
        if not letter:
            raise SystemExit("Письмо пустое")
        tool.config.set_value("general.cover_letter", letter, create=True)
        tool.config.save()
        print("Письмо сохранено:", folder.name)
        return
    if len(args) != 2 or not re.fullmatch(r"[0-9]+", args[1]):
        raise SystemExit("Укажите числовой ID вакансии")
    vacancy_id = args[1]
    path = Path("/settings") / (folder.name + ".toml")
    job = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    resume_id = job["resume_id"].strip()
    letter = tool.general_config.get("cover_letter", "").strip()
    if not resume_id or not letter:
        raise SystemExit("Выберите резюме и сохраните письмо")
    tool.captcha_handling = False
    api = tool.api_client
    api.max_retries = 1
    vacancy = api.get("/vacancies/" + vacancy_id)
    print(vacancy["name"], "|", vacancy["employer"]["name"], vacancy["alternate_url"])
    if vacancy.get("relations") or any(vacancy.get(k) for k in ("has_test", "archived", "response_url")):
        raise SystemExit("Отклик пропущен. Проверьте историю, статус и наличие анкеты.")
    suitable = api.get(f"/vacancies/{vacancy_id}/suitable_resumes")["items"]
    resume = next((r for r in suitable if r["id"] == resume_id), None)
    if not resume:
        raise SystemExit("Выбранное резюме недоступно для этой вакансии")
    print(folder.name, resume["title"], letter, sep="\n")
    if command == "preview-one":
        return
    api.post("/negotiations", {"resume_id": resume_id, "vacancy_id": vacancy_id, "message": letter})
    print("HH принял запрос. Статус:", api.get("/vacancies/" + vacancy_id).get("relations"))


args = sys.argv[1:]
if args == ["check-ai"]:
    from rules import check_ai
    check_ai()
    raise SystemExit(0)
if os.getenv("HH_SCHEDULED") == "1":
    from rules import ScheduledOperation, apply_vacancies
    apply_vacancies.Operation = ScheduledOperation

if args in (["login"], ["login", "--restart"], ["authorize"]):
    args = ["authorize"]
    if phone := os.getenv("HH_PHONE", "").strip():
        args.append(phone)

os.umask(0o077)
if args and args[0] in {"save-letter", "preview-one", "send-one"}:
    tool = DockerTool()
    tool.config_dir_path.mkdir(parents=True, exist_ok=True)
    with (tool.config_dir_path / ".single.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        targeted(tool, args[0], args)
    raise SystemExit(0)
raise SystemExit(DockerTool().run(args))
