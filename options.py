"""사용자가 고른 분류 기준. 되돌리기 기록과 같은 곳에 저장합니다."""

import json
from dataclasses import asdict, dataclass, field

from i18n import LANGUAGES, tr
from rules import PACKS

FORBIDDEN = '<>:"/\\|?*'
RESERVED = {"con", "prn", "aux", "nul"} | {"%s%d" % (p, n) for p in ("com", "lpt") for n in range(1, 10)}


@dataclass
class Options:
    packs: list = field(default_factory=list)    # 켠 단어 묶음 이름
    words: list = field(default_factory=list)    # [단어, 폴더] 직접 추가한 것
    titles: bool = False                         # 뜻 없는 이름에 제목 제안
    lang: str = "ko"                             # 화면과 새 폴더 이름의 언어
    grouped: list = field(default_factory=list)  # 묶겠다고 체크한 겹치는 이름. 다음에도 적용
    ai_folders: list = field(default_factory=list)  # AI가 고를 수 있는 폴더. 비면 처음 목록


def folder_name_problem(name, limit=50, what="폴더 이름"):
    """폴더(또는 파일) 이름으로 쓸 수 없으면 이유를, 괜찮으면 None."""
    if not name or name != name.strip() or len(name) > limit:
        return tr("%s은 1~%d자로, 앞뒤 빈칸 없이 적어 주세요.") % (tr(what), limit)
    if any(c in FORBIDDEN or ord(c) < 32 for c in name):
        return tr("%s에 %s 는 쓸 수 없습니다.") % (tr(what), FORBIDDEN)
    if name.startswith(".") or name.endswith(".") or name.split(".")[0].lower() in RESERVED:
        return tr("쓸 수 없는 %s입니다.") % tr(what)
    return None


def folder_path_problem(path):
    """'폴더' 또는 '바깥/안쪽' 두 단계까지. 쓸 수 없으면 이유를, 괜찮으면 None."""
    parts = path.split("/")
    if len(parts) > 2:
        return tr("폴더는 두 단계까지만 만들 수 있습니다.")
    for part in parts:
        problem = folder_name_problem(part)
        if problem:
            return problem
    return None


def load(path):
    try:
        data = json.loads(path.read_text("utf-8"))
        return Options(
            packs=[p for p in data.get("packs", []) if p in PACKS],
            words=[[w, f] for w, f in data.get("words", []) if w and folder_path_problem(f) is None],
            titles=data.get("titles") is True,
            grouped=[g for g in data.get("grouped", []) if isinstance(g, str) and folder_name_problem(g) is None],
            ai_folders=[f for f in data.get("ai_folders", []) if isinstance(f, str) and folder_name_problem(f) is None],
            lang=data.get("lang") if data.get("lang") in LANGUAGES else "ko",
        )
    except (OSError, ValueError, TypeError, AttributeError):
        return Options()


def save(path, chosen):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(chosen)), "utf-8")
