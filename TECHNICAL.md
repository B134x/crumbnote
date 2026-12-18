# Technical notes

## How it works

1. `ffmpeg` takes the sound out of the video, and [faster-whisper](https://github.com/SYSTRAN/faster-whisper) writes down the speech.
2. `ffmpeg` takes a picture every 1.5 seconds, and [RapidOCR](https://github.com/RapidAI/RapidOCR) reads the text in each one.
3. Crumbnote keeps one picture for each screen that changes.
4. If you pick a language under **Translate to**, a model on your computer translates the lines.
5. It writes one file beside the video and never overwrites an earlier one.

| Make | You get |
|---|---|
| Notes (.md) | What is said and what is on screen, with times and a picture of each screen |
| Plain text (.txt) | The same words with no times and no pictures, under **What's said** and **What's on screen** |
| Subtitles (.srt) | The spoken lines with their times, named so that players such as VLC find them. None stays longer than 7 seconds |

Subtitles need the sound alone, so Crumbnote skips reading the screen and finishes sooner.

Notes and text files mark a line **(unsure)** when the speech model doubted it. Play that part and check.

## What goes online

On first launch the Windows program downloads models from Hugging Face and argos-net.com and checks each against a recorded checksum. Running from source, `setup_app.py` also downloads Python packages from PyPI, checked by hash. The bigger speech model, if you ask for it, comes from Hugging Face.

After that your videos and notes stay on your computer, and Crumbnote sends no usage data. It keeps your settings and history in `Documents/Crumbnote/data`, and the Windows program keeps its models in `%LOCALAPPDATA%\Crumbnote\models`, so a newer version finds them. If the program is on another drive than Windows, models from an earlier version stay in its folder.

## Options

Video language and Translate to sit behind the arrow in the corner. The rest is under **Preferences**, with less common settings under **Advanced**.

| In the window | What it does |
|---|---|
| Video language | Detects the language, or takes the one you pick |
| Translate to | None, English, Indonesian, Chinese or Japanese. Untick **Keep original** for the translation alone |
| Save as | The kinds of file the small arrow offers |
| Include | Speech, screen text or both, in notes and text files |
| Use graphics card | See Speed below |
| App language | English, Indonesian, Chinese, Japanese or Javanese |
| Bigger speech model | Fewer mistakes, about 3 times slower at listening, 1.5 GB |
| Keep screenshots | Untick it for notes with words alone |
| Cancel | Stops the work and leaves no half-written notes |
| A grayed choice | The ⓘ beside it says why it cannot be used |
| About | The ⓘ in the bottom left corner: version, links, questions and answers, and disclaimer |
| Save to | Beside the file, or a folder you choose |
| History | What you made before. Right-click a line to open the file or folder |

An AI wrote the Indonesian, Chinese, Japanese and Javanese wording, and no native speaker has checked it. The notes keep English headings.

## Languages

The speech model recognises about 100 languages. It judges the language from the start of the video, so a video that mixes languages gets one of them.

Crumbnote reads screen text in Chinese (simplified and traditional), Japanese and Latin letters. It does not read Javanese script.

Translation works from English, Indonesian, Chinese and Japanese. Javanese speech is written down but not translated, because the standard translator got almost none of it right (from 0.1.5). Notes, text and subtitle files keep the original with the translation, unless you untick **Keep original**. A subtitle then shows the original above its translation.

Choose **Javanese** yourself for a Javanese video. Auto-detect usually hears it as Indonesian and then translates the garbled words, and Crumbnote no longer takes it to be Javanese on its own, because the bigger model mistook some Indonesian for it. Unusual names that stay on screen are passed to the speech model, which helps it spell them.

In the **Video language** list, green means few mistakes in testing, yellow means some and red means many. When translating into Indonesian, screen lines that are Indonesian already stay as they are.

### Test results

| Video | Speech characters wrong: standard / bigger model | Screen lines read exactly | Indonesian translation |
|---|---|---|---|
| Chinese | 22% / 12% | 10 of 12 simplified, 4 of 4 traditional | You get the gist, with wrong words |
| Japanese | 14% / 5% | 12 of 12 | You get the gist, with wrong words |
| Javanese | 37% / 21% | 12 of 12 | Not translated |

The Chinese, Japanese and Javanese speech figures date from before Crumbnote listened to all of the sound, and before it asked for Chinese in Simplified letters, which lowers the Chinese ones. This was a small test: nine clear, read-aloud recordings per language from [FLEURS](https://huggingface.co/datasets/google/fleurs) (CC-BY 4.0) and made-up screen lines in ordinary fonts. Expect worse from videos with music, fast talk or decorative text. English and Indonesian were measured separately, below.

The table measures Indonesian. I tried the other directions on fewer sentences, so treat them as less proven.

English and Indonesian speech, on 30 FLEURS recordings each (words wrong / characters wrong):

| Speech | Standard model | Bigger model |
|---|---|---|
| English | 4.7% / 2.0% | 3.7% / 1.8% |
| Indonesian | 21.3% / 8.8% | 14.1% / 6.8% |

These are processor figures. The graphics card scored within 2 points on words. On screen text, Crumbnote read 20 of 20 clean English lines and 19 of 20 Indonesian lines exactly.

In testing, "satellite" became "SMS" after the speech model heard it as "WeChat". When wording matters, ask a fluent person. For Javanese speech, pick **Javanese** yourself, because the standard model often hears it as Indonesian.

## Speed

Measured on a laptop with an RTX 4060, on a 143-second video:

| Job | Processor | Graphics card |
|---|---|---|
| Notes | 79 s | 23 s |
| Subtitles | 34 s | 7 s |
| Notes with English translation | 85 s | 24 s |

Scaled to an hour, notes would take about 10 minutes on that card and subtitles about 3. That is an estimate. Choosing **Speech** alone under **Include** skips the screen.

### 0.1.0 and 0.1.3

I ran both Windows programs on the same laptop, with speech on the processor and other programs open. Times and memory are medians.

| | 0.1.0 | 0.1.3 |
|---|---|---|
| Download | 207 MB | 207 MB |
| Window appears | 0.41 s | 0.41 s |
| Memory while idle | 67 MB | 67 MB |
| Peak memory while working | 3.5 GB | 3.5 GB |
| Talk, 2 min 15 s | 49 s, 327 words | 36 s, 326 words |
| Song, 4 min 36 s | 39 s, 163 words | 47 s, 241 words |

0.1.3 writes more of a song because it listens to all of the sound, and takes longer over it. On the talk, 0.1.0 ranged from 43 to 65 seconds, so I don't count the difference as a gain. I counted words; I did not check them for accuracy.

### Using a graphics card

Run `setup_app.py --gpu` (Windows). An NVIDIA card speeds up speech, translation and screen reading, and needs about 1.25 GB of NVIDIA's own libraries. An AMD or Intel card speeds up screen reading alone; I have not tested one. **Use graphics card** in **Preferences** switches it off, and if the card fails, Crumbnote carries on with the processor. Macs use the processor.

## Limits

- It can miss or repeat handwriting, tiny text and moving captions.
- Crumbnote listens to all of the sound, so it catches most singing. Where nobody speaks, it can still write a stray word.
- It can skip text shown for less than 1.5 seconds.
- Notes copy words from the video. If you paste them into an AI tool, treat them as quoted text: a video can contain words written to give an AI orders.

## Models and credits

| Job | Model | Size | Licence |
|---|---|---|---|
| Speech | [faster-whisper-small](https://huggingface.co/Systran/faster-whisper-small) | 486 MB | MIT |
| Speech, optional | [faster-whisper-large-v3-turbo](https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo) | 1.6 GB | MIT |
| Finding text on screen | PP-OCRv4 detector, ships with [RapidOCR](https://github.com/RapidAI/RapidOCR) | 16 MB | Apache-2.0 |
| Screen text | [PP-OCRv5](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_rec_onnx) by PaddlePaddle | 17 MB | Apache-2.0 |
| English to Indonesian | [OPUS-MT](https://github.com/Helsinki-NLP/Opus-MT) by Jörg Tiedemann and Santhosh Thottingal, packaged by [Argos Translate](https://github.com/argosopentech/argos-translate) | 68 MB | CC-BY 4.0 |
| All other translation | [M2M100 418M](https://huggingface.co/facebook/m2m100_418M) by Meta, in [gn64's smaller form](https://huggingface.co/gn64/M2M100_418M_CTranslate2) | 496 MB | MIT |

gn64's copy of M2M100 is a community upload. Crumbnote pins and checks the download, but nobody has compared its weights with Meta's.

The Python packages keep their own licences (MIT, BSD, Apache-2.0, MPL-2.0 and similar). `requirements.lock` lists them with their versions. This repository includes none of them. The Windows program bundles them with an LGPL build of FFmpeg, and its `licenses` folder holds their texts. Video formats such as H.264 carry patents in some countries.

## For developers

```powershell
.venv\Scripts\python.exe -m unittest
```

| File | Holds |
|---|---|
| `app.py` | The window |
| `notes.py` | Turning a video into notes |
| `history.py`, `home.py` | What was made before, and where the app's files are |
| `translate.py` | Translation into Indonesian |
| `ui_text.py` | The window's words in other languages |
| `get_model.py`, `setup_app.py` | Setup |
