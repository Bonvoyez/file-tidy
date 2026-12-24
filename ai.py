"""이 컴퓨터에서 도는 AI(Ollama)로 파일 이름을 보고 폴더를 고릅니다.

127.0.0.1 에만 말을 겁니다. 파일 이름은 컴퓨터 밖으로 나가지 않고, 파일 내용은 읽지 않습니다.
"""

import json
import urllib.error
import urllib.request

from options import folder_name_problem

HOST = "http://127.0.0.1:11434"
MODEL = "qwen3.5:2b"
MODEL_SIZE = "2.7GB"
NONE = "-"  # 어느 폴더도 아님

# 화면에서 바꿀 수 있는 처음 폴더 목록과, AI에게 알려 주는 설명
DEFAULT_FOLDERS = {
    "ko": ["학업", "업무", "금융", "여행", "건강", "취업"],
    "en": ["School", "Work", "Finance", "Travel", "Health", "Career"],
}
HINTS = {
    "학업": "수업, 강의, 과제, 시험, 논문", "School": "classes, lectures, homework, exams, papers",
    "업무": "회의, 보고서, 기획, 제안서, 회사 일", "Work": "meetings, reports, proposals, company work",
    "금융": "세금, 급여, 은행, 카드, 보험, 영수증", "Finance": "tax, salary, bank, card, insurance, receipts",
    "여행": "항공권, 숙소, 일정, 여권", "Travel": "flights, hotels, itineraries, passports",
    "건강": "병원, 진료, 처방, 검진, 운동", "Health": "hospital, prescriptions, checkups, exercise",
    "취업": "이력서, 자기소개서, 면접, 채용, 포트폴리오", "Career": "resumes, cover letters, interviews, portfolios",
}

# 작은 모델은 예시를 보여 줘야 "모르면 -"를 제대로 고릅니다.
EXAMPLES = {
    "ko": [("자료구조론 9주차.pdf", "학업"), ("abc123.pdf", NONE), ("법인카드 정산 품의.xlsx", "업무"), ("우리집 고양이.jpg", NONE),
           ("종합소득세 신고서.pdf", "금융"), ("새 폴더 백업.zip", NONE), ("삿포로 숙소 바우처.pdf", "여행"), ("최종본(2).docx", NONE)],
    "en": [("biology week 9.pdf", "School"), ("abc123.pdf", NONE), ("staff meeting agenda.docx", "Work"), ("my dog.jpg", NONE),
           ("property tax bill.pdf", "Finance"), ("old backup.zip", NONE), ("Osaka hostel voucher.pdf", "Travel"), ("final(2).docx", NONE)],
}

# 윈도우·맥의 프록시 설정을 타고 밖으로 나가지 않게 막습니다.
_LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class AIError(Exception):
    pass


def _open(path, body=None, timeout=10):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(HOST + path, data, {"Content-Type": "application/json"})
    try:
        return _LOCAL.open(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        raise AIError(error.read(500).decode("utf-8", "replace"))
    except (OSError, ValueError) as error:
        raise AIError(str(error))


def _json(response):
    try:
        with response:
            return json.loads(response.read())
    except (OSError, ValueError) as error:
        raise AIError(str(error))


def running():
    try:
        _json(_open("/api/version", timeout=2))
        return True
    except AIError:
        return False


def has_model(model=MODEL):
    models = _json(_open("/api/tags")).get("models", [])
    return any(m.get("name") == model for m in models)


def pull(progress, stopped=lambda: False, model=MODEL):
    """모델을 내려받습니다. progress(0~100)."""
    last = {}
    try:
        with _open("/api/pull", {"model": model}, timeout=600) as response:
            for line in response:
                if stopped():
                    return
                last = json.loads(line)
                if last.get("error"):
                    raise AIError(last["error"])
                if last.get("total"):
                    progress(100 * last.get("completed", 0) // last["total"])
    except (OSError, ValueError) as error:
        raise AIError(str(error))
    if last.get("status") != "success":
        raise AIError("download incomplete")


def parse_folders(text):
    """'학업, 업무' → 폴더 이름으로 쓸 수 있는 것만."""
    names = []
    for part in text.split(","):
        name = part.strip()
        if name and name != NONE and name not in names and folder_name_problem(name) is None:
            names.append(name)
    return names[:12]


def prompt(folders, lang="ko"):
    lines = ["- %s: %s" % (f, HINTS[f]) if f in HINTS else "- %s" % f for f in folders]
    if lang == "en":
        head = "Pick the folder for a file based only on its name.\nFolders:\n"
        tail = "\n- %s: none of these, or you are not sure" % NONE
    else:
        head = "파일 이름만 보고 알맞은 폴더를 고르세요.\n폴더:\n"
        tail = "\n- %s: 해당 없음, 또는 확실하지 않음" % NONE
    return head + "\n".join(lines) + tail


def _messages(filename, folders, lang):
    messages = [{"role": "system", "content": prompt(folders, lang)}]
    for name, folder in EXAMPLES["en" if lang == "en" else "ko"]:
        # 사용자가 목록에서 뺀 폴더의 예시는 보여 주지 않습니다.
        if folder == NONE or folder in folders:
            messages.append({"role": "user", "content": name})
            messages.append({"role": "assistant", "content": json.dumps({"folder": folder}, ensure_ascii=False)})
    messages.append({"role": "user", "content": filename})
    return messages


def choose(filename, folders, lang="ko", model=MODEL):
    """폴더 이름 또는 None. 답은 목록 안에서만 나오도록 형식을 고정합니다."""
    schema = {
        "type": "object",
        "properties": {"folder": {"type": "string", "enum": folders + [NONE]}},
        "required": ["folder"],
    }
    reply = _json(_open("/api/chat", {
        "model": model, "stream": False, "think": False, "format": schema,
        "options": {"temperature": 0, "num_predict": 40},
        "messages": _messages(filename, folders, lang),
    }, timeout=120))
    try:
        folder = json.loads(reply["message"]["content"])["folder"]
    except (KeyError, TypeError, ValueError):
        return None
    return folder if folder in folders else None
