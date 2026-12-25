"""사용자가 고른 분류 기준. 되돌리기 기록과 같은 곳에 저장합니다."""

import json
from dataclasses import asdict, dataclass, field

from i18n import LANGUAGES, tr

FORBIDDEN = '<>:"/\\|?*'
THEMES = ("system", "light", "dark")
RESERVED = {"con", "prn", "aux", "nul"} | {"%s%d" % (p, n) for p in ("com", "lpt") for n in range(1, 10)}


@dataclass
class Options:
    lang: str = "ko"                                # 화면과 새 폴더 이름의 언어
    theme: str = "system"                           # 화면 색: system | light | dark


def folder_name_problem(name, limit=50, what="폴더 이름"):
    """폴더(또는 파일) 이름으로 쓸 수 없으면 이유를, 괜찮으면 None."""
    if not name or name != name.strip() or len(name) > limit:
        return tr("%s은 1~%d자로, 앞뒤 빈칸 없이 적어 주세요.") % (tr(what), limit)
    if any(c in FORBIDDEN or ord(c) < 32 for c in name):
        return tr("%s에 %s 는 쓸 수 없습니다.") % (tr(what), FORBIDDEN)
    if name.startswith(".") or name.endswith(".") or name.split(".")[0].lower() in RESERVED:
        return tr("쓸 수 없는 %s입니다.") % tr(what)
    return None


def load(path):
    try:
        data = json.loads(path.read_text("utf-8"))
        theme = data.get("theme")
        return Options(
            theme=theme if theme in THEMES else "system",
            lang=data.get("lang") if data.get("lang") in LANGUAGES else "ko",
        )
    except (OSError, ValueError, TypeError, AttributeError):
        return Options()


def save(path, chosen):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(chosen)), "utf-8")
