"""분류 규칙. 폴더 이름이나 단어를 바꾸고 싶으면 이 파일만 고치면 됩니다."""

REVIEW_FOLDER = "확인 필요"
INSTALLER_FOLDER = "설치파일"

# 파일 이름에 이 단어가 있으면 해당 폴더로 (위에서부터 먼저 맞는 것)
# 영어 단어는 앞뒤에 다른 영어 글자가 없을 때만 맞는 것으로 봅니다.
NAME_RULES = {
    "영수증": ["영수증", "거래명세", "세금계산서", "receipt", "invoice"],
    "과제": ["과제", "레포트", "리포트", "homework", "assignment"],
    "계약서": ["계약서", "contract"],
    "이력서": ["이력서", "자기소개서", "자소서", "resume"],
    "화면캡처": ["스크린샷", "스크린 샷", "화면 캡처", "화면캡처", "screenshot", "screen shot"],
}

# 파일 종류(확장자)별 폴더
EXTENSION_RULES = {
    "사진": "jpg jpeg png gif bmp webp heic heif tif tiff svg raw cr2 nef",
    "동영상": "mp4 mov avi mkv wmv webm m4v",
    "음악": "mp3 wav m4a flac aac ogg wma",
    "문서": "pdf doc docx hwp hwpx ppt pptx xls xlsx csv txt rtf md odt ods odp pages numbers key",
    "압축파일": "zip 7z rar tar gz tgz bz2 xz egg alz",
    INSTALLER_FOLDER: "exe msi msix appx dmg pkg apk iso",
}
