"""화면·폴더 이름의 한국어/영어 전환. 코드에는 한국어를 쓰고, 영어는 아래 표에서 찾습니다."""

LANGUAGES = ("ko", "en")
lang = "ko"


def set_language(value):
    global lang
    lang = value if value in LANGUAGES else "ko"


def tr(text):
    return EN.get(text, text) if lang == "en" else text


EN = {
    # 폴더와 묶음
    "영수증": "Receipts", "과제": "Homework", "계약서": "Contracts", "이력서": "Resumes", "화면캡처": "Screenshots",
    "학생": "Student", "직장·생활": "Work & life", "취업": "Job hunting",
    "사진": "Pictures", "동영상": "Videos", "음악": "Music", "문서": "Documents", "압축파일": "Archives",
    "설치파일": "Installers", "확인 필요": "Needs review",
    # 이유와 알림
    "확장자가 없음": "no extension",
    "숨김 파일": "hidden file",
    "바로가기": "shortcut",
    "내려받는 중인 파일": "still downloading",
    "폴더": "folder",
    "일반 파일이 아님": "not a regular file",
    "정리 도구 자신의 파일": "part of this app",
    "파일 이름": "File name",
    "폴더 이름": "Folder name",
    "폴더를 찾을 수 없습니다.": "Folder not found.",
    "홈 폴더나 드라이브 전체는 정리할 수 없습니다. 그 안의 폴더를 골라 주세요.": "Your home folder or a whole drive can't be tidied. Choose a folder inside it.",
    "읽을 수 없음": "can't be read",
    "'%s'이(가) 바로가기라서 옮기지 않음": "not moved: '%s' is a shortcut",
    "'%s'이라는 파일이 있어 폴더를 만들 수 없음": "can't create the folder: a file named '%s' exists",
    "파일이 옮겨졌거나 바뀌어 이름을 고칠 수 없습니다.": "Can't rename: the file was moved or replaced.",
    "같은 이름의 파일이 이미 있습니다.": "A file with that name already exists.",
    "코드 프로젝트 폴더는 정리할 수 없습니다. 파일을 옮기면 프로젝트가 깨질 수 있습니다.": "Code project folders can't be tidied: moving files could break the project.",
    "%s 파일": "%s file",
    "%s는 모르는 종류": "unknown type %s",
    "이름에 '%s'": "name has '%s'",
    "다른 파일로 바뀌어 있어 그대로 둠": "left alone: a different file is there now",
    "파일이 옮겨졌거나 없어져 되돌리지 못함": "not restored: the file was moved or deleted",
    "미리보기 이후 파일이 바뀌어 건너뜀": "skipped: changed since the preview",
    "같은 이름이 있어 '%s'(으)로 되돌림": "name taken, restored as '%s'",
    "되돌리지 못함: %s": "not restored: %s",
    "옮기지 못함: %s": "not moved: %s",
    "폴더는 두 단계까지만 만들 수 있습니다.": "Folders can be at most two levels deep.",
    "%s은 1~%d자로, 앞뒤 빈칸 없이 적어 주세요.": "%s must be 1-%d characters with no spaces at either end.",
    "%s에 %s 는 쓸 수 없습니다.": "%s can't contain %s",
    "쓸 수 없는 %s입니다.": "That %s isn't allowed.",
    # 화면
    "파일 정리 도구": "FileTidy",
    "① 정리할 폴더를 고르세요. 고르기만 해서는 아무것도 옮기지 않습니다.": "① Choose a folder. Nothing moves just by choosing it.",
    "다운로드 폴더": "Downloads", "바탕화면": "Desktop", "다른 폴더…": "Other folder…", "연습용 폴더": "Practice folder",
    "② 미리보기 확인. '넣기' 칸을 누르면 빼고, '새 이름' 칸을 누르면 원래 이름과 바꿔 고릅니다.": "② Check the preview. Click 'Include' to leave a file out, or 'New name' to keep its original name.",
    "③ 정리하기": "③ Tidy", "되돌리기": "Undo", "이름 수정": "Rename", "위치 열기": "Show in folder",
    "파일은 지우지 않고 옮기기만 합니다. 인터넷을 사용하지 않습니다.": "Files are only moved, never deleted. No internet is used.",
    "미리보기": "Preview", "정리 결과": "Results",
    "넣기": "Include", "새 이름": "New name", "옮길 폴더": "Move to", "이유": "Reason",
    "원래 이름": "Original name", "지금 이름": "Current name", "알림": "Note",
    "'확인 필요' 폴더: 어떤 종류인지 알 수 없는 파일을 모읍니다. 열어 보고 직접 정리하세요.": "'Needs review' folder: files of unknown type. Open them and sort by hand.",
    "아직 정리한 것이 없습니다.": "Nothing tidied yet.",
    "분류 기준 (고르지 않으면 파일 종류별로만 나눕니다)": "Sorting rules (with none chosen, files are sorted by type)",
    "뜻 없는 이름에 제목 제안 (txt, md, docx, hwpx)": "Suggest titles for meaningless names (txt, md, docx, hwpx)",
    "추가로 묶기:": "Also group:",
    "이름에": "If name has", "이 있으면 폴더": "use folder", "추가": "Add", "삭제": "Remove",
    "단어를 적어 주세요.": "Type a word.",
    "추가할 수 없습니다": "Can't add",
    "그대로 둠": "keep in place",
    "옮길 파일 %d개": "Files to move: %d",
    "파일 고르기": "Choose a file",
    "먼저 표에서 파일 한 줄을 눌러 주세요.": "Click a file in the table first.",
    "열 수 없습니다": "Can't open",
    "파일이 그 자리에 없습니다.": "The file isn't there.",
    "새 이름 (확장자는 그대로 둡니다)": "New name (the extension stays)",
    "이름을 고칠 수 없습니다": "Can't rename",
    "직접 수정함": "renamed by you",
    "이름 바뀜": "renamed",
    "접근 권한이 필요합니다": "Permission needed",
    "이 폴더를 읽을 수 없습니다.\n맥: 시스템 설정 > 개인정보 보호 및 보안 > 파일 및 폴더에서 허용해 주세요.": "This folder can't be read.\nMac: allow it in System Settings > Privacy & Security > Files and Folders.",
    "건드리지 않는 항목 %d개 (눌러서 보기)": "Left alone: %d (click to see)",
    "겹치는 이름으로 묶기:": "Group by shared name:",
    "%s (%d개)": "%s (%d)",
    "%s 폴더 안에 %s 만들기 (%d개)": "In %s, make %s (%d)",
    "%s (새 이름: %s)": "%s (new name: %s)",
    "정리할까요?": "Tidy now?",
    "%s\n\n위 폴더의 파일 %d개를 선택한 대로 옮깁니다.\n나중에 '되돌리기'로 되돌릴 수 있습니다.": "%s\n\nFiles to move in this folder: %d.\nYou can reverse this later with 'Undo'.",
    "정리하지 못했습니다": "Couldn't tidy",
    "%d개를 옮겼습니다. ": "Files moved: %d. ",
    "이름이 바뀐 파일 %d개 (위쪽).": "Renamed: %d (at the top).",
    "이름이 바뀐 파일은 없습니다.": "No files were renamed.",
    " 옮기지 못한 파일 %d개.": " Not moved: %d.",
    "%m월 %d일 %H:%M": "%b %d %H:%M",
    "되돌릴까요?": "Undo?",
    "%s에 정리한 파일 %d개를 원래 자리로 옮깁니다.": "Tidied on %s. Files to move back: %d.",
    "되돌리지 못했습니다": "Couldn't undo",
    "%d개를 되돌렸습니다. 정리할 때 만든 폴더는 비어 있으면 함께 지웁니다.": "Files restored: %d. Empty folders made by tidying are removed.",
}
