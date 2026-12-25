"""앱에 들어 있는 AI 실행기(llama.cpp)로 파일 이름을 보고 폴더를 고릅니다.

실행기는 AI를 쓰는 동안만 127.0.0.1 에서 돕니다. 파일 이름은 컴퓨터 밖으로 나가지 않고, 파일 내용은 읽지 않습니다.
인터넷은 처음 한 번 모델 파일을 내려받을 때만 씁니다.
"""

import atexit
import hashlib
import json
import os
import secrets
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from options import folder_name_problem
from tidy import state_dir

MODEL = "Qwen3.5-2B-Q4_K_M.gguf"
MODEL_URL = ("https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/"
             "f6d5376be1edb4d416d56da11e5397a961aca8ae/" + MODEL)
MODEL_BYTES = 1280835840
MODEL_SHA256 = "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223"
MODEL_SIZE = "1.3GB"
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

# 내 컴퓨터끼리의 연결이 프록시를 타고 밖으로 나가지 않게 막습니다.
_LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class AIError(Exception):
    pass


def runtime_path():
    """앱에 함께 넣은 llama-server. 없으면 None."""
    base = os.environ.get("FILE_TIDY_LLM")
    base = Path(base) if base else Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "llm"
    path = base / ("llama-server.exe" if sys.platform == "win32" else "llama-server")
    return path if path.is_file() else None


def model_path():
    return state_dir() / "models" / MODEL


def has_model():
    try:
        return model_path().stat().st_size == MODEL_BYTES
    except OSError:
        return False


def _https_context():
    context = ssl.create_default_context()
    try:  # 만든 앱에는 인증서 목록이 없는 컴퓨터(맥)가 있어 함께 넣습니다.
        import certifi
        context.load_verify_locations(certifi.where())
    except ImportError:
        pass
    return context


def download(progress, stopped=lambda: False):
    """모델 파일을 받습니다. 끊기면 이어받고, 내용이 다르면 버립니다. progress(0~100)."""
    target = model_path()
    partial = target.with_name(target.name + ".part")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        done = partial.stat().st_size if partial.exists() else 0
        if done < MODEL_BYTES:
            request = urllib.request.Request(MODEL_URL, headers={"User-Agent": "FileTidy"})
            if done:
                request.add_header("Range", "bytes=%d-" % done)
            with urllib.request.urlopen(request, timeout=60, context=_https_context()) as response:
                if done and response.status != 206:
                    done = 0  # 이어받기를 지원하지 않으면 처음부터
                with open(partial, "ab" if done else "wb") as handle:
                    while not stopped():
                        block = response.read(1 << 20)
                        if not block:
                            break
                        handle.write(block)
                        done += len(block)
                        progress(min(100, 100 * done // MODEL_BYTES))
        if stopped():
            return
        if done < MODEL_BYTES:
            raise AIError("download incomplete")
        digest = hashlib.sha256()
        with open(partial, "rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
        if digest.hexdigest() != MODEL_SHA256:
            partial.unlink()
            raise AIError("downloaded file is damaged")
        os.replace(partial, target)
    except (OSError, ValueError) as error:
        raise AIError(str(error))


class Server:
    """with Server() as server: server.choose(...). 나오면 실행기를 끄고 메모리를 돌려줍니다."""

    def __init__(self, stopped=lambda: False):
        self.stopped = stopped
        self.process = None

    def __enter__(self):
        program = runtime_path()
        if program is None:
            raise AIError("AI runtime is missing")
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        self.url = "http://127.0.0.1:%d" % port
        # 같은 컴퓨터의 다른 프로그램이나 웹페이지가 쓰지 못하게 매번 새 열쇠를 만듭니다.
        self.key = secrets.token_hex(16)
        atexit.register(self.close)
        try:
            try:
                self._start(program, port)
            except AIError:
                # 그래픽 장치를 쓰지 못하는 컴퓨터(가상 컴퓨터 등)에서는 CPU로만 다시 켭니다.
                self.close()
                self._start(program, port, "--device", "none")
        except BaseException:
            self.close()
            raise
        return self

    def _start(self, program, port, *extra):
        log = model_path().with_name("server.log")
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            with open(log, "wb") as out:
                # 모델은 이름만 넘깁니다. 한글 사용자 이름이 든 경로를 피하기 위해서입니다.
                self.process = subprocess.Popen(
                    [str(program), "-m", MODEL, "--host", "127.0.0.1", "--port", str(port),
                     "-c", "2048", "-np", "1", "--no-ui", *extra],
                    cwd=str(model_path().parent), env=dict(os.environ, LLAMA_API_KEY=self.key),
                    stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
        except OSError as error:
            raise AIError(str(error))
        self._wait()

    def _wait(self):
        end = time.time() + 180
        while time.time() < end and not self.stopped():
            if self.process.poll() is not None:
                raise AIError("AI could not start (see %s)" % model_path().with_name("server.log"))
            try:
                self._request("/health")
                return
            except AIError:
                time.sleep(0.3)
        if not self.stopped():
            raise AIError("AI took too long to start")

    def __exit__(self, *_):
        self.close()
        atexit.unregister(self.close)

    def close(self):
        if self.process and self.process.poll() is None:
            self.process.kill()
            self.process.wait()

    def _request(self, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.url + path, data, {
            "Content-Type": "application/json", "Authorization": "Bearer " + self.key,
        })
        try:
            with _LOCAL.open(request, timeout=120) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as error:
            raise AIError(error.read(500).decode("utf-8", "replace"))
        except (OSError, ValueError) as error:
            raise AIError(str(error))

    def choose(self, filename, folders, lang="ko"):
        """폴더 이름 또는 None. 답은 목록 안에서만 나오도록 형식을 고정합니다."""
        schema = {
            "type": "object",
            "properties": {"folder": {"type": "string", "enum": folders + [NONE]}},
            "required": ["folder"],
            "additionalProperties": False,
        }
        reply = self._request("/v1/chat/completions", {
            "messages": _messages(filename, folders, lang),
            "temperature": 0, "max_tokens": 40,
            "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {"type": "json_schema", "json_schema": {"name": "pick", "strict": True, "schema": schema}},
        })
        try:
            folder = json.loads(reply["choices"][0]["message"]["content"])["folder"]
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        return folder if folder in folders else None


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
