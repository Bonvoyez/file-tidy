"""앱에 들어 있는 AI 실행기(llama.cpp)로 파일 이름과 문서 앞부분을 보고 폴더를 고릅니다.

실행기는 AI를 쓰는 동안만 127.0.0.1 에서 돕니다. 파일 이름과 내용은 컴퓨터 밖으로 나가지 않습니다.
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
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

from tidy import state_dir

MODEL = "Qwen3.5-2B-Q4_K_M.gguf"
MODEL_URL = ("https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/"
             "f6d5376be1edb4d416d56da11e5397a961aca8ae/" + MODEL)
MODEL_BYTES = 1280835840
MODEL_SHA256 = "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223"
MODEL_SIZE = "1.3GB"
NONE = "-"  # 어느 폴더도 아님

# AI가 파일을 나누는 갈래. 화면에서 버튼으로 켜고 끕니다.
DEFAULT_FOLDERS = {
    "ko": ["학교", "교회", "업무", "취업", "금융", "여행", "건강", "동아리"],
    "en": ["School", "Church", "Work", "Career", "Finance", "Travel", "Health", "Club"],
}
HINTS = {
    "학교": "대학 수업, 과제, 편입·입학 서류, 교과과정, 학점, 시험, 강의, 성적·재학증명서, 장학금, 실습 보고서, 논문",
    "School": "classes, lectures, homework, lab reports, exams, transcripts, certificates, grades, papers, scholarships",
    "교회": "예배, 설교, 수련회, 순모임, 기도제목, 청년부, 대학부, 교구, 새가족, 말씀 나눔, 성경, 찬양, 간증, 선교, 목사님",
    "Church": "worship, prayer, sermon, bible, praise, testimony, small group, retreat, mission, pastor",
    "업무": "회의, 보고서, 기획, 제안서, 업무분장, 프로젝트 일정, 회사 일", "Work": "meetings, reports, proposals, company work",
    "금융": "세금, 급여, 은행, 카드, 보험, 영수증", "Finance": "tax, salary, bank, card, insurance, receipts",
    "여행": "항공권, 숙소, 일정, 여권", "Travel": "flights, hotels, itineraries, passports",
    "건강": "병원, 진료, 처방, 검진, 운동", "Health": "hospital, prescriptions, checkups, exercise",
    "취업": "이력서, 자기소개서, 면접, 채용, 직무적성검사, 포트폴리오", "Career": "resumes, cover letters, interviews, portfolios",
    "동아리": "동아리, 회원 모집, 회비, 공연, 정기모임", "Club": "club, members, dues, events, recruiting",
}
# 같은 파일을 '문서 성격'으로도 나눠 선택지를 만듭니다.
KINDS = {
    "ko": ["과제", "수업자료", "증명서", "신청서", "보고서", "기획안", "기도·나눔", "이력서", "영수증", "논문"],
    "en": ["Homework", "Lecture notes", "Certificates", "Applications", "Reports", "Plans", "Prayer and sharing",
           "Resumes", "Receipts", "Papers"],
}
HINTS.update({
    "과제": "과제, 숙제, 실습, 제출", "수업자료": "강의, 발표자료, 교재, 슬라이드",
    "증명서": "성적증명서, 재학증명서, Transcript, 자격증", "신청서": "신청서, 지원서, 설문지, 동의서",
    "보고서": "보고서, 결과 분석, 보고, 실험 결과", "기획안": "기획안, 행사 계획, 일정표, 준비물",
    "기도·나눔": "기도문, 간증, 나눔, 묵상", "이력서": "이력서, 자기소개서, Resume, 경력",
    "영수증": "영수증, 청구서, 고지서, 결제", "논문": "논문, Abstract, Introduction, References",
    "Homework": "homework, assignment, lab, due date", "Lecture notes": "lecture, slides, textbook, course notes",
    "Certificates": "transcript, certificate, enrollment, license", "Applications": "application, form, survey, consent",
    "Reports": "report, analysis, results, findings", "Plans": "plan, event, schedule, checklist",
    "Prayer and sharing": "prayer, testimony, sharing, devotion", "Resumes": "resume, CV, cover letter, experience",
    "Receipts": "receipt, invoice, bill, payment", "Papers": "paper, abstract, introduction, references",
})
# 내용을 읽을 수 없는 파일에는 이름만으로 된 예시를 보여 줍니다.
NAME_EXAMPLES = {
    "ko": [("자료구조론 9주차.pdf", "학교"), ("abc123.pdf", NONE), ("법인카드 정산 품의.xlsx", "업무"), ("우리집 고양이.jpg", NONE),
           ("종합소득세 신고서.pdf", "금융"), ("새 폴더 백업.zip", NONE), ("삿포로 숙소 바우처.pdf", "여행"), ("최종본(2).docx", NONE),
           ("알고리즘 과제3.pdf", "과제"), ("졸업증명서.pdf", "증명서"), ("장학금 신청서.hwp", "신청서"), ("MT 기획안.hwp", "기획안"),
           ("편입학 모집요강.pdf", "학교"), ("셀모임 말씀 나눔.docx", "교회"), ("인적성 기출 정리.txt", "취업")],
    "en": [("biology week 9.pdf", "School"), ("abc123.pdf", NONE), ("staff meeting agenda.docx", "Work"), ("my dog.jpg", NONE),
           ("property tax bill.pdf", "Finance"), ("old backup.zip", NONE), ("Osaka hostel voucher.pdf", "Travel"), ("final(2).docx", NONE),
           ("algorithms homework 3.pdf", "Homework"), ("diploma.pdf", "Certificates"), ("grant application.docx", "Applications"),
           ("picnic plan.docx", "Plans")],
}
# 어느 갈래도 아닌 예시. 이것이 있어야 작은 모델이 "모르면 -"를 고릅니다.
NONE_EXAMPLES = {
    "ko": [("abc123.pdf", ""), ("우리집 고양이.jpg", ""), ("IMG_1.png", "아메리카노 4500 영업시간")],
    "en": [("abc123.pdf", ""), ("my dog.jpg", ""), ("IMG_1.png", "Americano 4.50 opening hours")],
}

# 내 컴퓨터끼리의 연결이 프록시를 타고 밖으로 나가지 않게 막습니다.
_LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class AIError(Exception):
    pass


_JOBS = []  # 작업 개체는 이 앱이 끝날 때까지 열어 둬야 합니다.


def _die_with_parent(process):
    """윈도우에서 이 앱이 작업 관리자로 강제 종료돼도 AI 서버가 메모리에 남지 않게 함께 끝냅니다."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        class Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class Extended(ctypes.Structure):
            _fields_ = [("Basic", Basic), ("IoInfo", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateJobObjectW.restype = wintypes.HANDLE
        kernel.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
        kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        job = kernel.CreateJobObjectW(None, None)
        info = Extended()
        info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if job and kernel.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)) \
                and kernel.AssignProcessToJobObject(job, int(process._handle)):
            _JOBS.append(job)
    except Exception:
        pass  # 못 묶어도 AI는 돌아가야 합니다. 정상 종료 때는 atexit이 서버를 끕니다.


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
            request = urllib.request.Request(MODEL_URL, headers={"User-Agent": "FileSsok"})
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
                     "-c", "8192", "-np", "1", "--no-ui", *extra],
                    cwd=str(model_path().parent), env=dict(os.environ, LLAMA_API_KEY=self.key),
                    stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                _die_with_parent(self.process)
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

    def choose_topic(self, filename, folders, lang="ko", content=""):
        """주제는 두 가지 방식으로 묻고, 답이 갈리면 그 둘 중에서 다시 고릅니다.

        예시를 보여 주며 묻는 방식과 설명만 주고 단순하게 묻는 방식은 틀리는 파일이 서로 다릅니다.
        """
        first = self.choose(filename, folders, lang, content)
        if not content or first is None:
            return first
        second = self.choose(filename, folders, lang, content, plain=True)
        if second is None or second == first:
            return first
        return self.choose(filename, [first, second], lang, content, plain=True) or first

    def choose(self, filename, folders, lang="ko", content="", plain=False):
        """폴더 이름 또는 None. 답은 목록 안에서만 나오도록 형식을 고정합니다."""
        schema = {
            "type": "object",
            "properties": {"folder": {"type": "string", "enum": folders + [NONE]}},
            "required": ["folder"],
            "additionalProperties": False,
        }
        reply = self._request("/v1/chat/completions", {
            "messages": (_plain_messages if plain else _messages)(filename, folders, lang, content),
            "temperature": 0, "max_tokens": 40,
            "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {"type": "json_schema", "json_schema": {"name": "pick", "strict": True, "schema": schema}},
        })
        try:
            folder = json.loads(reply["choices"][0]["message"]["content"])["folder"]
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        return folder if folder in folders else None

def _plain(text):
    return unicodedata.normalize("NFC", text).casefold()


def named_folder(filename, folders, content=""):
    """AI가 못 고른 파일: 갈래 이름이 내용(없으면 파일 이름)에 한 가지만 나오면 그 폴더."""
    for text in (content, filename):
        hits = [f for f in folders if _plain(f) in _plain(text)]
        if len(hits) == 1:
            return hits[0]
    return None


def prompt(rules, lang="ko", with_content=True):
    """rules: [(폴더 이름, 설명)]"""
    lines = ["- %s: %s" % rule if rule[1] else "- %s" % rule[0] for rule in rules]
    if not with_content:
        head = ("Pick the folder for a file based on its name.\nFolders:\n" if lang == "en"
                else "파일 이름을 보고 알맞은 폴더를 고르세요.\n폴더:\n")
        tail = ("\n- %s: none of these, or you are not sure" if lang == "en" else "\n- %s: 해당 없음, 또는 확실하지 않음") % NONE
    elif lang == "en":
        head = "Look at the contents of the document first, use the file name only as a hint, and pick its folder.\nFolders:\n"
        tail = "\n- %s: none of these, or you are not sure" % NONE
    else:
        head = "문서 내용을 가장 먼저 보고, 파일 이름은 참고만 해서 알맞은 폴더를 고르세요.\n폴더:\n"
        tail = "\n- %s: 해당 없음, 또는 확실하지 않음" % NONE
    return head + "\n".join(lines) + tail


def _question(filename, content, lang):
    """내용을 앞에, 파일 이름을 뒤에 둡니다."""
    name = ("File name: %s" if lang == "en" else "파일 이름: %s") % filename
    if not content:
        return name
    return "%s:\n%s\n%s" % ("Contents" if lang == "en" else "내용", content, name)


def _examples(rules, lang):
    """폴더마다 설명의 단어로 예시를 만듭니다. 작은 모델은 예시가 있어야 잘 고릅니다."""
    made = []
    for folder, description in rules:
        words = [w.strip() for w in description.split(",") if w.strip()]
        for start, name in ((0, "자료.pdf"), (2, "문서(1).pdf")):
            pair = words[start:start + 2]
            if not pair:
                continue
            if lang == "en":
                content = "About %s and %s" % (pair[0], pair[-1])
                name = ("notes.pdf", "file(1).pdf", "summary.pdf")[start // 2]
            elif start == 0:
                content = "이번 주 %s 안내와 %s 정리" % (pair[0], pair[-1])
            elif start == 2:
                content = "%s, %s 관련 내용입니다" % (pair[0], pair[-1])
            else:
                content = "%s에 대해 %s까지 적은 자료" % (pair[0], pair[-1])
            made.append((_question(name, content, lang), folder))
    return made + [(_question(name, content, lang), NONE) for name, content in NONE_EXAMPLES[lang]]


def _plain_messages(filename, folders, lang, content):
    """예시 없이 폴더 설명만 주고 묻습니다."""
    lang = "en" if lang == "en" else "ko"
    lines = "\n".join("- %s: %s" % (f, HINTS[f]) if f in HINTS else "- %s" % f for f in folders)
    if lang == "en":
        system = "Read the document and pick where it belongs. Use the file name only as a hint.\n%s\n- %s: none of these"
    else:
        system = "문서를 읽고 어느 곳의 문서인지 고르세요. 파일 이름은 참고만 하세요.\n%s\n- %s: 어디에도 해당 없음"
    return [{"role": "system", "content": system % (lines, NONE)},
            {"role": "user", "content": _question(filename, content, lang)}]


def _messages(filename, folders, lang, content=""):
    lang = "en" if lang == "en" else "ko"
    rules = [(name, HINTS.get(name, "")) for name in folders]
    messages = [{"role": "system", "content": prompt(rules, lang, bool(content))}]
    if content:
        examples = _examples(rules, lang)
    else:
        names = {name for name, _ in rules}
        examples = [(_question(name, "", lang), folder) for name, folder in NAME_EXAMPLES[lang]
                    if folder == NONE or folder in names]
    for question, folder in examples:
        messages.append({"role": "user", "content": question})
        messages.append({"role": "assistant", "content": json.dumps({"folder": folder}, ensure_ascii=False)})
    messages.append({"role": "user", "content": _question(filename, content, lang)})
    return messages
