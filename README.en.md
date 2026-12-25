<p align="center"><img src="assets/icon.png" width="128" alt="FileSsok icon"></p>

# FileSsok

[한국어](README.md) | **English**

A desktop app that moves the files piling up in your Downloads folder or Desktop into folders by type.
**Nothing moves until you have checked the preview, and you can undo it.**

- File names and contents never leave your computer. No account or fee needed.
- An [AI that runs on your own computer](#ai-sorting) picks folders from file names and contents; everything else is sorted by type.

> The app starts in Korean. Press **English** on the start screen to switch; folders created from then on get English names.

## Download

| Your computer | File |
|---|---|
| Windows | [FileSsok-windows.exe](https://github.com/Bonvoyez/filessok/releases/latest/download/FileSsok-windows.exe) |
| Mac, Apple Silicon (M1 or later) | [FileSsok-mac-apple-silicon.zip](https://github.com/Bonvoyez/filessok/releases/latest/download/FileSsok-mac-apple-silicon.zip) |
| Mac, Intel | [FileSsok-mac-intel.zip](https://github.com/Bonvoyez/filessok/releases/latest/download/FileSsok-mac-intel.zip) |

## First launch

The app has no paid Apple or Microsoft signature, so your computer warns you the first time. Make sure you downloaded it from this repository. All the code is here to read.

- **Windows:** on "Windows protected your PC", choose `More info` > `Run anyway`.
- **Mac:** unzip, move `FileSsok.app` to Applications and open it. If blocked, press `Done` (not `Move to Trash`), then go to **System Settings > Privacy & Security** and choose `Open Anyway`. Allow folder access when asked.

## How to use

1. Try it on a **copy** of an unimportant folder first.
2. On the start screen use **Choose a folder to tidy** to pick Downloads, Desktop or any other folder. The language is also chosen there.
3. You first see the folder **as it is now**. Press **Analyze** at the bottom right to see the **After tidying** view, grouped by folder. The left side shows **Now** and the right side **After tidying**, so you can compare them. Click a file on the left to see where it goes.
4. Happy with it? Press **Apply**. Files move only then.
5. Check the results. Under **↩ Undo**, choose `Undo the last tidy` or `Undo all`.

In the list: click a file's or folder's checkbox to leave it out. Double-click or right-click a file to rename it, show where it is, or keep its original name.

## Folders

Press **Analyze** and the AI reads the files; the resulting folders appear as buttons above the list, all switched on. Switch one off and its files go to their **second choice** (the document kind, such as Certificates or Reports), or **stay where they are** if there is none. Press again to bring it back.

Files the AI does not pick are sorted by type:

| English folder | Korean folder | Files |
|---|---|---|
| Pictures | 사진 | jpg, png, heic, gif … |
| Videos | 동영상 | mp4, mov, mkv … |
| Music | 음악 | mp3, wav, m4a … |
| Documents | 문서 | pdf, docx, hwp, pptx, xlsx, txt … |
| Archives | 압축파일 | zip, 7z, rar … |
| Installers | 설치파일 | exe, msi, dmg, pkg … |
| Needs review | 확인 필요 | unknown types |

## AI sorting

> Not in the downloadable app yet; it arrives with the next release.

The AI picks a category by **looking at the file's contents first, using the name only as a hint**. It runs on your computer: **file names and contents are never sent out.**

It reads txt, md, csv, hwp, hwpx, docx, pptx, xlsx and zip (the names inside). On macOS it also reads PDF (including scans), doc, rtf and text in images. Pictures without text are judged by name.

1. Choose a folder and press **Analyze**; a progress bar shows. `Cancel` stops it.
2. The first time, it asks to download the AI model (about 1.3GB). Analyzing files needs no internet. When the app starts it asks GitHub once whether a newer version exists and, if so, shows a button at the top; no file information is sent.
3. Check the result and uncheck any file you want to leave. Nothing moves until you press **Apply**, and you can undo.

- **The AI can be wrong.** On our own test names, 80-95% of its suggestions were right, and it leaves some files alone when unsure.
- It needs about 1.5GB of disk space and about 2GB of spare memory, and can take a few seconds per file on a slow computer.
- The model is stored in `.file-tidy/models` in your home folder. If you delete it, it is downloaded again.
- Uses [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT) and [Qwen3.5-2B](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF) (Apache 2.0).

## Safety

- Your files are moved, never deleted or overwritten.
- Folders, shortcuts, hidden files and unfinished downloads are left alone.
- Your home folder, whole drives and code projects (`.git`, `.hg`, `.svn`) are refused.
- Undo removes only the empty folders the app created.
- On a Mac, each file keeps its "Date Added".

## Limits

- The AI feature was tested on Linux, not yet on macOS or Windows.
- Try it on unimportant files or a copy first.
- Moving a file can break programs that refer to it by path.
- Windows has passed automated tests only; nobody has checked its screen by eye.
- The undo history and settings, including file names and paths, are stored in `.file-tidy` in your home folder.

Report problems in [Issues](https://github.com/Bonvoyez/filessok/issues), hiding any personal information in file names.

## For developers

Python 3.9+ with Tk 8.6+, standard library only. Run `python3 app.py`; test with `python3 -m unittest -v`. For the AI feature, run `python3 tools/get_llama.py` first; measure model accuracy with `python3 tools/ai_eval.py`.
