<p align="center"><img src="assets/logo.png" width="96" alt="A slice of bread with a bite out of it"></p>

<h1 align="center">Crumbnote</h1>

<p align="center">Turns a video into notes you can read and search.</p>

![The Crumbnote window, closed on the left and with its options open on the right](images/app.png)

Crumbnote writes down what people say and what the screen shows, with a picture of each screen. It works on videos saved on your computer. It can also make subtitles and translate them. It is free, needs no account and does not summarise.

## Set up

On Windows:

1. Download **Crumbnote-windows.zip** from this page's **Releases**.
2. Unzip it into a folder of your own, such as Documents.
3. Open **Crumbnote.exe**. On first launch it asks to download 1.1 GB of models. If you cancel, **Download models** brings it back.

The program is not signed, so Windows may say it protected your PC. If you got the file from this page, choose **More info**, then **Run anyway**.

On a graphics card, screen reading speeds up by itself. Speech stays on the processor; run from source for NVIDIA speech.

### Run from source (Mac, Linux, or NVIDIA speech)

You need Python 3.12 and ffmpeg (Mac: `brew install python@3.12 python-tk@3.12 ffmpeg`). Download this repository, then run `python3.12 setup_app.py` (Windows: `py -3.12 setup_app.py --gpu`) and open **Crumbnote.command** or **Crumbnote.bat**. I have tested Windows only.

## Use

Select **Choose video…**, then **Make notes**, then **Open file**. The file appears beside your video. The small arrow next to **Make notes** switches to plain text or subtitles.

The arrow in the bottom corner opens the video language, **Translate to** and **Preferences**.

## What you get

A Markdown file and a folder of pictures. A shortened example:

```markdown
# lecture

## What's said

**0:02** Always check who owns a record.

## What's on screen

### 0:00

- Check the owner on every request

![screen at 0:00](lecture-frames/0-00.jpg)
```

Check translations before you rely on them. Javanese comes out poorly.

## More

- [Technical notes](TECHNICAL.md): how it works, languages, test results, models and privacy
- [Licence](LICENSE): MIT
