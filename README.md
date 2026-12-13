<p align="center"><img src="assets/logo.png" width="96" alt="A slice of bread with a bite out of it"></p>

<h1 align="center">Crumbnote</h1>

<p align="center">Turns a video into notes you can read and search.</p>

<p align="center">
  <a href="https://github.com/B134x/crumbnote/actions/workflows/tests.yml"><img src="https://github.com/B134x/crumbnote/actions/workflows/tests.yml/badge.svg" alt="Test status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-MIT-blue" alt="Licence: MIT"></a>
  <img src="https://img.shields.io/badge/python-3.12-blue" alt="Python 3.12">
  <img src="https://img.shields.io/badge/runs-offline-blue" alt="Runs offline once set up">
  <a href="https://github.com/B134x/crumbnote/releases/latest"><img src="https://img.shields.io/github/v/release/B134x/crumbnote" alt="Latest release"></a>
  <a href="https://github.com/B134x/crumbnote/releases"><img src="https://img.shields.io/github/downloads/B134x/crumbnote/total" alt="Downloads"></a>
</p>

Crumbnote writes down what people say in a video and what its screen shows, with a picture of each screen. It can save the words as notes, plain text or subtitles, and translate them. It runs on your computer, costs nothing and needs no account.

![The Crumbnote window after making notes, closed on the left and with its options open on the right](images/app.png)

## What you get

This came out of a short video made for this page. See the [whole notes file](examples/lesson.md), and its subtitles translated into [Chinese](examples/lesson.zh.srt), [Japanese](examples/lesson.ja.srt) or [Indonesian](examples/lesson.id.srt). Crumbnote translates into those three and English.

<table>
<tr><th width="50%">A screen in the video</th><th width="50%">What Crumbnote wrote</th></tr>
<tr>
<td><img src="images/example-screen.png" alt="A slide titled Check the owner, with two lines of text"></td>
<td>

**0:00** Today we look at how to keep a small web app safe.

**0:03** First, check who owns every record.

On screen:
- 1\. Check the owner
- Every record belongs to someone.
- Ask who, on every request.

</td>
</tr>
</table>

## Run it

On Windows, the ready-made program is the short way. To run from source instead, download this repository (**Code**, then **Download ZIP**), unzip it and follow your row.

| System | Install first | Set up (once) | Open |
|---|---|---|---|
| **Windows program** | Nothing | Unzip the [latest release](https://github.com/B134x/crumbnote/releases/latest) into a folder of your own | `Crumbnote.exe` |
| Windows | [Python 3.12](https://www.python.org/downloads/), then `winget install ffmpeg` | `py -3.12 setup_app.py` | `Crumbnote.bat` |
| Windows with a graphics card | The same | `py -3.12 setup_app.py --gpu` | `Crumbnote.bat` |
| Mac | `brew install python@3.12 python-tk@3.12 ffmpeg` | `python3.12 setup_app.py` | `Crumbnote.command` |
| Linux | `python3.12`, `python3-tk`, `ffmpeg` | `python3.12 setup_app.py` | `./Crumbnote.command` |

The program asks to download about 1.1 GB of models on first launch, and setup from source downloads them too. The program is not signed, so Windows may say it protected your PC: if you got it from the release page, choose **More info**, then **Run anyway**.

`--gpu` adds about 1.3 GB for an NVIDIA card, which makes it several times faster.

I use the app on Windows. The automated tests also run on Mac and Linux, but nobody has used the window there.

## Use it

1. Select **Choose file…** and pick a video, or audio such as a voice note.
2. Select **Make notes**. The small arrow beside it switches to plain text or subtitles.
3. Select **Open file**. The video stays chosen, so you can change a setting and make another file.

The arrow in the bottom right corner opens the language, **Translate to** and **Preferences**. The ⓘ in the bottom left shows the version and links.

![Preferences with Advanced open, and the About window](images/settings.png)

## How it works

![A video is listened to and its screen read, then saved as a file, with or without translation](images/how-it-works.svg)

## Good to know

- Check translations before you rely on them. Javanese speech is written down but not translated.
- It writes down what it hears and sees. It does not summarise.
- It can miss handwriting, tiny text and captions that change fast.
- Singing comes out less reliably than talking.
- Use videos you have the right to use.

## More

| Page | What is in it |
|---|---|
| [Questions and answers](FAQ.md) | What works, what does not, and how to use it |
| [Technical notes](TECHNICAL.md) | Languages, accuracy, speed, models and privacy |
| [Security](SECURITY.md) | How to report a problem |
| [Licence](LICENSE) | MIT |
