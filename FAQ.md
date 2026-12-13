# Questions and answers

## What it does

**What is Crumbnote for?**
You give it a video or an audio file, and it writes down what is said and what is on screen. You get notes (`.md`),
plain text or subtitles (`.srt`).

**Does it cost anything, or need an account?**
No. It runs on your computer.

**Does it need the internet?**
On first launch it downloads 1.1 GB of models. After that it works offline.

**Is anything I open sent anywhere?**
No. Your files stay on your computer, and Crumbnote sends no usage data.

## What works

**Which files can I use?**
Video: `.mp4`, `.mov`, `.m4v`, `.webm`, `.mkv`. Audio: `.mp3`, `.m4a`, `.ogg`, `.opus`, `.wav`, `.aac`, `.flac`.

**Can I use a WhatsApp voice note?**
Yes. Save it to a folder first (WhatsApp Desktop can do that), then select **Choose file…**.

**Which languages can it hear?**
English, Indonesian, Chinese, Japanese and Javanese are the ones on the list. The coloured box beside each shows how it
did in testing: green for few mistakes, yellow for some, red for many.

**What can it translate into?**
English, Indonesian, Chinese and Japanese. Check a translation before you rely on it. It does not translate Javanese
speech (from 0.1.5).

## What does not work, or works badly

**Can I paste a link to a video?**
No. Save the video yourself, then choose the file. Use videos you have the right to use.

**Will it get song lyrics right?**
Often not all of them. It misses words and swaps similar sounding ones. If the video shows the lyrics, tick
**Screen** under **Include**: the words read from the screen can be closer than the words it heard.

**Is the bigger speech model always better?**
It makes fewer mistakes on clear talk and takes about 3 times longer. On a short sung clip it can do worse, so try
both when it matters.

**My Javanese video came out as Indonesian.**
Choose **Javanese** under **Video language**. Auto-detect does not find it.

**What about a video that mixes languages?**
It picks one language for the whole file.

**Handwriting, tiny text, fast captions?**
It can miss them.

## Using it

**It guessed the wrong language.**
Choose it yourself under **Video language**, then make the notes again.

**Why is a choice grayed out?** (from 0.1.4)
It cannot do anything with what you have chosen. Select the ⓘ beside it to see why.

**What does (unsure) mean?** (from 0.1.4)
The speech model doubted that line. Play it and check.

**Do I need a graphics card?**
No. The Windows download listens with the processor. A graphics card makes it read the screen faster.

**Where do my files go?**
Beside the file you chose, or in the folder you set under **Preferences**. Settings and history are in
`Documents\Crumbnote\data`. The Windows program keeps its models in `%LOCALAPPDATA%\Crumbnote\models`.

**How do I update?**
Open About (the ⓘ in the bottom left corner), select **Check for updates**, and unzip the new version. Your models
stay where they are.

**Windows says it protected my PC.**
The program is not signed. If you downloaded it from the releases page here, select **More info**, then
**Run anyway**.

**Is there a Mac or Linux version?**
The automated tests run on both, but nobody has used the window there, and there is no ready made download.

## Still stuck?

[Open an issue](https://github.com/B134x/crumbnote/issues) and say what you did and what you saw. Leave out anything
private.
