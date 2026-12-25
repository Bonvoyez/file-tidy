"""분류 규칙. 폴더 이름을 바꾸고 싶으면 이 파일만 고치면 됩니다."""

REVIEW_FOLDER = "확인 필요"
INSTALLER_FOLDER = "설치파일"
# 이 폴더의 파일은 내용을 읽어도 알 수 있는 것이 없어 AI에게 묻지 않습니다.
NO_AI_FOLDERS = ("디자인", "글꼴", "도면·3D")

# 파일 종류(확장자)별 폴더. 같은 확장자를 두 폴더에 적으면 뒤의 것만 남으니 한 곳에만 적습니다.
# 여기에 없는 종류(dll, winmd, sys 같은 시스템 파일 등)는 '확인 필요'로 갑니다. 직접 만든 파일이 아니라서 일부러 비워 둡니다.
EXTENSION_RULES = {
    "사진": "jpg jpeg jfif png gif bmp webp avif heic heif tif tiff svg ico raw cr2 nef dng arw orf rw2 raf",
    "디자인": "psd ai xd fig sketch indd eps",
    "동영상": "mp4 mov avi mkv wmv webm m4v flv mpg mpeg 3gp f4v srt smi vtt ass",
    "음악": "mp3 wav m4a m4b flac aac ogg opus wma aiff aif ape amr mid midi",
    "문서": (
        "pdf doc docx docm dotx hwp hwpx hwt ppt pptx pptm ppsx potx xls xlsx xlsm xlsb xltx csv txt rtf md odt ods odp "
        "pages numbers key epub mobi azw3 gdoc gsheet gslides gform"
    ),
    "압축파일": "zip 7z rar tar gz tgz bz2 tbz tbz2 xz txz lzma zst lz4 z cab egg alz",
    "코드": (
        "py pyw pyi ipynb rmd js mjs cjs jsx ts tsx vue svelte java class kt kts scala groovy c h cpp cc cxx hpp hh cs vb "
        "go rs rb php pl swift lua dart r jl sql sh bash zsh bat cmd ps1 html htm css scss sass less json jsonc yaml yml "
        "toml ini cfg conf xml"
    ),
    "데이터": "tsv parquet db sqlite sqlite3 sav dta rdata rds mat npy npz pkl h5 hdf5 arff",
    "글꼴": "ttf otf woff woff2 ttc fon",
    "도면·3D": "dwg dxf stl obj fbx blend step stp 3mf 3ds skp gcode ifc",
    INSTALLER_FOLDER: "exe msi msp msix msixbundle appx appxbundle dmg pkg apk apks xapk ipa deb rpm appimage iso",
}
