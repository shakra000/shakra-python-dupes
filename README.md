# dupes — find duplicate files

Find duplicate files in a folder and see how much space you would get back. Nothing is deleted without your say.

Live page: **https://shakra000.github.io/shakra-python-dupes/**

> **بالعربية:** أداة بايثون تجد الملفات المكرّرة في أي مجلد وتخبرك كم مساحة تحرّرها، ولا تحذف شيئاً إلا بأمر منك.

**Try it in your browser, nothing to install:** https://shakra000.github.io/shakra-python-dupes/

Find the duplicate files eating your disk, and get the space back. Standard library only, no install, no dependencies.

There are two versions of the same idea: a command-line tool (`dupes.py`, below) and a web page you can open right now. Both use the same rule, find files whose bytes match, keep the oldest copy, and show the biggest waste first.

## Why

Your Downloads folder ends up with `beach-sunset.jpg`, `beach-sunset (1).jpg`, and the same photo again from WhatsApp. Same picture, three times, and you only notice when the disk is full.

`dupes` walks a folder, finds files with identical content, shows you which copy it would keep, and how much space the extra copies waste. It is read-only until you ask it to delete, and then it asks you first.

## In the browser

Open https://shakra000.github.io/shakra-python-dupes/ and drop a folder, or pick files on a phone. It lists the duplicate groups with the space they waste, biggest first, and marks the oldest copy in each group as the one to keep.

The page reads your files inside the browser tab. Nothing is uploaded to a server, there is no account, and nothing is deleted, so it is safe to try on a folder you care about. A "Try it with sample files" button shows what the result looks like before you pick anything.

## Use it

One line, no install step:

```bash
curl -fsSL -o ~/.local/bin/dupes https://raw.githubusercontent.com/shakra000/shakra-python-dupes/main/dupes.py && chmod +x ~/.local/bin/dupes && dupes ~/Downloads
```

Or clone and run it in place:

```bash
git clone https://github.com/shakra000/shakra-python-dupes.git
cd shakra-python-dupes
python3 dupes.py ~/Downloads
```

## What it prints

```
3 duplicate groups, 4 extra copies, 13.4 MB wasted

1. 8.4 MB each, 2 copies, 8.4 MB wasted
   keep    /home/you/Downloads/lecture-recording.mp4
   remove  /home/you/Downloads/whatsapp/lecture-recording.mp4

2. 2.3 MB each, 3 copies, 4.7 MB wasted
   keep    /home/you/Downloads/photos/beach-sunset.jpg
   remove  /home/you/Downloads/photos/beach-sunset (1).jpg
   remove  /home/you/Downloads/whatsapp/IMG-20261211-WA0003.jpg

3. 315.5 KB each, 2 copies, 315.5 KB wasted
   keep    /home/you/Downloads/cv-final.pdf
   remove  /home/you/Downloads/Downloads/cv-final.pdf

Nothing deleted. Run with --delete to remove the extra copies.
```

The biggest waste comes first, so you see the important part without scrolling.

## Deleting

```bash
dupes ~/Downloads --delete
```

It lists what it is about to remove, tells you how much that frees, and waits for you to type `yes`. Then it deletes every copy except the oldest one in each group, so the file you have had longest is the one that stays.

Files are only ever deleted inside the folder you scanned. Anything else that shows up in a group is skipped and reported.

## Options

| Option | What it does |
| --- | --- |
| `path` | Folder to scan. Default: the current folder. |
| `--min-size 1m` | Ignore files smaller than this (`k`, `m`, `g` suffixes). |
| `--ext jpg,png` | Only look at these extensions. |
| `--all` | Print every group, not just the ten biggest. |
| `--hidden` | Include hidden files and folders. |
| `--json` | Machine readable output for scripts. |
| `--delete` | Remove the extra copies, keeping the oldest of each group. |
| `--yes` | Skip the confirmation question (for scripts). |

## How it decides two files are the same

1. It reads the size of every file. Files with a unique size cannot have a duplicate, so they are never opened.
2. Files that share a size are read once and fingerprinted with BLAKE2b, 1 MB at a time, so a 10 GB folder does not fill your memory.
3. Same fingerprint means same content, whatever the file is called. Files that share a size but differ in content are correctly reported as different.

That means a second pass over a big folder only reads the files that could actually be duplicates.

## Tests

```bash
python3 tests/test_dupes.py
```

Fifteen checks: same content under different names, same size but different content, three copies, empty files, the minimum-size and extension filters, hidden files, the oldest copy being the one kept, biggest waste first, the JSON shape, deleting keeps one copy, deleting never touches files outside the scanned folder, and nothing is deleted without a yes.

## One honest limit

Two files are "the same" when their bytes are the same. A photo you re-saved at a different quality, or a PDF re-exported, will not be caught. That is on purpose: this tool never guesses, so it never deletes something that is only similar.

## Ideas or something missing?

Email majidayehyashakra@gmail.com, or open an issue here.

## License

MIT. See [LICENSE](LICENSE).
