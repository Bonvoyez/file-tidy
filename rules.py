"""분류 규칙. 폴더 이름을 바꾸고 싶으면 이 파일만 고치면 됩니다."""

REVIEW_FOLDER = "확인 필요"
INSTALLER_FOLDER = "설치파일"

# 파일 종류(확장자)별 폴더
EXTENSION_RULES = {
    "사진": "jpg jpeg png gif bmp webp heic heif tif tiff svg raw cr2 nef",
    "동영상": "mp4 mov avi mkv wmv webm m4v",
    "음악": "mp3 wav m4a flac aac ogg wma",
    "문서": "pdf doc docx hwp hwpx ppt pptx xls xlsx csv txt rtf md odt ods odp pages numbers key",
    "압축파일": "zip 7z rar tar gz tgz bz2 xz egg alz",
    INSTALLER_FOLDER: "exe msi msix appx dmg pkg apk iso",
}
