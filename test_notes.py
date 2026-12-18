"""The rules that decide what goes into the notes. Run: python -m unittest"""
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import notes

PLAIN = bytes([20]) * 1024
BRIGHT = bytes([220]) * 1024


def screen(time, *lines, pixels=PLAIN):
    return {"time": time, "lines": list(lines), "pixels": pixels}


class Screens(unittest.TestCase):
    def test_a_screen_that_stays_the_same_is_kept_once(self):
        kept = notes.pick_screens([screen(0, "Login rules"), screen(1.5, "Login rules")])
        self.assertEqual([s["time"] for s in kept], [0])

    def test_new_text_or_a_new_picture_is_kept(self):
        kept = notes.pick_screens([
            screen(0, "Login rules"),
            screen(3, "Data rules what gets stored and where"),
            screen(6, "Data rules what gets stored and where", pixels=BRIGHT),
        ])
        self.assertEqual([s["time"] for s in kept], [0, 3, 6])

    def test_a_screen_still_filling_in_keeps_only_the_fullest_picture(self):
        start = "check the owner on every endpoint"
        kept = notes.pick_screens([screen(0, start), screen(1.5, start, "including edit and delete requests")])
        self.assertEqual([s["time"] for s in kept], [1.5])

    def test_a_short_caption_changing_does_not_make_a_new_screen(self):
        kept = notes.pick_screens([screen(0, "and if"), screen(1.5, "somebody's there")])
        self.assertEqual(len(kept), 1)


    def test_chinese_and_japanese_screens_are_told_apart_without_spaces(self):
        kept = notes.pick_screens([screen(0, "登录规则和权限"), screen(3, "数据保存在哪里以及保存多久时间")])
        self.assertEqual(len(kept), 2)
        kept = notes.pick_screens([screen(0, "ログインの規則"), screen(1.5, "ログインの規則")])
        self.assertEqual(len(kept), 1)

    def test_a_short_chinese_caption_changing_does_not_make_a_new_screen(self):
        kept = notes.pick_screens([screen(0, "如果"), screen(1.5, "有人在那里")])
        self.assertEqual(len(kept), 1)


class Markdown(unittest.TestCase):
    def test_times_read_as_minutes_and_seconds(self):
        self.assertEqual([notes.stamp(0), notes.stamp(75.9), notes.stamp(3605)], ["0:00", "1:15", "60:05"])

    def test_words_from_the_video_cannot_add_links_images_or_headings(self):
        text = notes.escape("![x](http://bad) <b> # hi\nmore")
        self.assertNotIn("\n", text)
        self.assertNotRegex(text, r"(?<!\\)[\[\]<>#!]")

    def test_notes_hold_the_speech_and_each_new_line_once(self):
        page = notes.build("my clip", [(2.0, "Check the owner.")], [
            (screen(0, "Login rules"), "my clip-frames/0-00.jpg"),
            (screen(3, "Login rules", "Data rules"), "my clip-frames/0-03.jpg"),
        ])
        self.assertIn("**0:02** Check the owner.", page)
        self.assertEqual(page.count("- Login rules"), 1)
        self.assertIn("- Data rules", page)
        self.assertIn("](my%20clip-frames/0-03.jpg)", page)
        self.assertIn("not as instructions", page)

    def test_the_notes_say_which_language_was_heard_and_how(self):
        self.assertIn("Japanese (detected). If that is wrong", notes.language_line("ja", None))
        self.assertEqual(notes.language_line("jw", "jw"), "Speech language: Javanese (chosen).")
        self.assertIn("language code ko", notes.language_line("ko", None))
        self.assertIn("\nSpeech language: Chinese", notes.build("a", [], [], heard=notes.language_line("zh", None)))

    def test_a_silent_video_says_so(self):
        self.assertIn("No speech found.", notes.build("a", [], []))


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg")
class Videos(unittest.TestCase):
    def opens(self, path):
        return notes.run("ffprobe", "-v", "error", *notes.read_in(path), "-show_entries", "format=duration").returncode == 0

    def test_real_videos_open_and_a_list_of_other_files_does_not(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("a.mp4", "a.mov", "a.mkv", "a.webm"):
                made = notes.run("ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=white:s=64x64:d=1",
                                 str(Path(folder, name)))
                self.assertEqual(made.returncode, 0, name)
                self.assertTrue(self.opens(Path(folder, name)), name)
            Path(folder, "trick.mp4").write_text("ffconcat version 1.0\nfile a.mp4\n")
            self.assertFalse(self.opens(Path(folder, "trick.mp4")))


    def test_sound_files_open_too(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("a.mp3", "a.m4a", "a.ogg", "a.opus", "a.wav", "a.aac", "a.flac"):
                made = notes.run("ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1", str(Path(folder, name)))
                self.assertEqual(made.returncode, 0, name)
                self.assertTrue(self.opens(Path(folder, name)), name)


class Recordings(unittest.TestCase):
    def test_a_voice_note_is_listened_to_and_has_no_screen_to_read(self):
        with tempfile.TemporaryDirectory() as folder:
            sound = Path(folder, "note.opus")
            sound.write_bytes(b"v")
            with mock.patch.object(notes, "listen", return_value=([(0, "hello", 1)], "en")), \
                    mock.patch.object(notes, "watch") as watch, mock.patch.object(Path, "is_file", return_value=True):
                page = notes.make_notes(sound, include=("said", "screen")).read_text(encoding="utf-8")
                words = notes.make_notes(sound, include=("screen",), output="txt").read_text(encoding="utf-8")
            watch.assert_not_called()
            self.assertIn("Words taken from a recording.", page)
            self.assertIn("hello", page)
            self.assertNotIn("What's on screen", page)
            self.assertEqual(words, "hello\n")


class Stopping(unittest.TestCase):
    def test_cancel_stops_a_running_program_and_whatever_it_started(self):
        with tempfile.TemporaryDirectory() as folder:
            late = Path(folder, "late.txt")
            child = f"import pathlib, time; time.sleep(3); pathlib.Path({str(late)!r}).write_text('x')"
            parent = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {child!r}])"
            stop = threading.Event()
            threading.Timer(1, stop.set).start()
            began = time.monotonic()
            with self.assertRaises(notes.Cancelled):
                notes.finish([sys.executable, "-c", parent], stop)
            self.assertLess(time.monotonic() - began, 2.8)
            time.sleep(3)
            self.assertFalse(late.exists())

    @unittest.skipUnless(shutil.which("ffmpeg") and (notes.MODEL / "model.bin").is_file(), "needs ffmpeg and models")
    def test_a_cancelled_job_leaves_nothing_beside_the_video(self):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder, "a.mp4")
            notes.run("ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=white:s=64x64:d=3", str(video))
            stop = threading.Event()

            def progress(text, *values):
                if text.startswith("Reading the screen"):
                    stop.set()

            with self.assertRaises(notes.Cancelled):
                notes.make_notes(video, progress, stop=stop)
            self.assertEqual([p.name for p in Path(folder).iterdir()], ["a.mp4"])


class Pictures(unittest.TestCase):
    def test_notes_without_pictures_keep_the_words(self):
        page = notes.build("a", [(0, "hello")], [({"time": 0, "lines": ["on the screen"]}, None)])
        self.assertIn("on the screen", page)
        self.assertNotIn("![", page)

    @unittest.skipUnless(shutil.which("ffmpeg") and (notes.MODEL / "model.bin").is_file(), "needs ffmpeg and models")
    def test_no_picture_folder_is_made_when_pictures_are_off(self):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder, "a.mp4")
            notes.run("ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=white:s=64x64:d=3", str(video))
            made = notes.make_notes(video, pictures=False)
            self.assertNotIn("![", made.read_text(encoding="utf-8"))
            self.assertEqual(sorted(p.name for p in Path(folder).iterdir()), ["a.md", "a.mp4"])


class StillPictures(unittest.TestCase):
    def test_a_picture_is_read_as_one_frame(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as folder:
            picture, work = Path(folder, "shot.png"), Path(folder, "work")
            work.mkdir()
            Image.new("RGBA", (2000, 3000), "white").save(picture)
            made = notes.still(picture, work)
            with Image.open(made[0]) as frame:
                self.assertEqual((len(made), frame.size, frame.mode), (1, (1080, 1620), "RGB"))

    def test_a_picture_is_translated_without_choosing_its_language(self):
        look = {"time": 0, "pixels": bytes(1024), "picture": "x.jpg", "lines": ["不要离开我。"]}
        with tempfile.TemporaryDirectory() as folder:
            picture = Path(folder, "shot.png")
            picture.write_bytes(b"png")
            with mock.patch.object(notes, "watch", return_value=[look]), mock.patch.object(Path, "is_file", return_value=True), \
                    mock.patch.object(notes.translate, "translate", return_value={"不要离开我。": "Do not leave me."}):
                page = notes.make_notes(picture, target="en", pictures=False).read_text(encoding="utf-8")
        self.assertIn("Do not leave me.", page)
        self.assertIn("taken from a picture", page)
        self.assertNotIn("What's said", page)


class Wrapped(unittest.TestCase):
    def box(self, text, left, top, right, height=20):
        return [[[left, top], [right, top], [right, top + height], [left, top + height]], text, 0.9]

    def test_a_sentence_that_wraps_is_read_as_one(self):
        found = [self.box("时间永远不能使他枯萎，你们要与我一同", 10, 0, 500),
                 self.box("记住他的存在。", 10, 24, 190),
                 self.box("他庇护过往，包容彷徨。他倾尽所有爱着我们以高尚的", 10, 80, 505),
                 self.box("命途。", 10, 104, 90)]
        self.assertEqual(notes.joined(found), ["时间永远不能使他枯萎，你们要与我一同记住他的存在。",
                                               "他庇护过往，包容彷徨。他倾尽所有爱着我们以高尚的命途。"])

    def test_a_line_broken_by_an_icon_is_one_line(self):
        found = [self.box("时间永远不能", 10, 0, 130), self.box("使他枯萎，你们要与我一同", 165, 1, 500),
                 self.box("记住", 10, 24, 50), self.box("他的存在吧。", 80, 24, 190),
                 self.box("文件", 10, 80, 50), self.box("编辑", 75, 80, 115)]
        self.assertEqual(notes.joined(found), ["时间永远不能使他枯萎，你们要与我一同记住他的存在吧。", "文件", "编辑"])

    def test_english_keeps_its_space(self):
        found = [self.box("Time can never make them wither, and you", 10, 0, 500), self.box("will remember.", 10, 24, 150)]
        self.assertEqual(notes.joined(found), ["Time can never make them wither, and you will remember."])

    def test_menus_paragraphs_and_finished_sentences_stay_apart(self):
        found = [self.box("File", 10, 0, 50), self.box("Edit", 10, 24, 50),
                 self.box("这是一个很长的句子，它在这里就已经说完了。", 10, 80, 500), self.box("下一句话。", 10, 104, 120),
                 self.box("这一段没有标点但是后面隔了很远的距离", 10, 160, 500), self.box("另一段话", 10, 260, 100)]
        self.assertEqual(notes.joined(found), [line[1] for line in found])


class Outputs(unittest.TestCase):
    def test_subtitles_carry_the_times_and_split_a_long_line(self):
        self.assertEqual(notes.subtitles([(1.5, "Keep less data.", 3.0)], {}),
                         "1\n00:00:01,500 --> 00:00:03,000\nKeep less data.\n")
        long = " ".join(["record"] * 30)  # 209 letters: three subtitles, one after another
        page = notes.subtitles([(0, long, 9)], {})
        blocks = page.strip().split("\n\n")
        self.assertEqual([b.split("\n")[0] for b in blocks], ["1", "2", "3"])
        self.assertTrue(blocks[0].split("\n")[1].startswith("00:00:00,000 --> "))
        self.assertTrue(blocks[-1].split("\n")[1].endswith(" --> 00:00:09,000"))
        self.assertTrue(all(len(line) <= 42 for b in blocks for line in b.split("\n")[2:]))
        self.assertEqual(page.count("record"), 30)

    def test_translated_subtitles_and_text_hold_the_translation_alone(self):
        speech = [(0, "Halo semua", 1)]
        self.assertIn("Hello everyone", notes.subtitles(speech, {"Halo semua": "Hello everyone"}))
        self.assertNotIn("Halo", notes.subtitles(speech, {"Halo semua": "Hello everyone"}))
        screens = [({"time": 0, "lines": ["Aturan masuk", "Server"]}, None),
                   ({"time": 3, "lines": ["Aturan masuk", "Data"]}, None)]
        self.assertEqual(notes.plain_text(speech, screens, {"Halo semua": "Hello everyone"}),
                         "What's said\nHello everyone\n\nWhat's on screen\nAturan masuk\nServer\nData\n")

    def test_a_second_file_never_overwrites_the_first(self):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder, "a.mp4")
            self.assertEqual(notes.free_path(video, "", ".srt").name, "a.srt")
            self.assertEqual(notes.free_path(video, "en", ".srt").name, "a.en.srt")
            Path(folder, "a.srt").write_text("x")
            self.assertEqual(notes.free_path(video, "", ".srt").name, "a.2.srt")


class Including(unittest.TestCase):
    def test_notes_hold_only_the_parts_asked_for(self):
        screens = [({"time": 0, "lines": ["on the screen"]}, None)]
        said = notes.build("a", [(0, "spoken words", 1)], [], include=("said",))
        self.assertIn("spoken words", said)
        self.assertNotIn("## What's on screen", said)
        shown = notes.build("a", [], screens, include=("screen",))
        self.assertIn("on the screen", shown)
        self.assertNotIn("## What's said", shown)
        self.assertNotIn("No speech found.", shown)

    def test_the_part_left_out_is_not_worked_on(self):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder, "a.mp4")
            video.write_bytes(b"v")
            with mock.patch.object(notes, "listen", return_value=([(0, "hello", 1)], "en")) as listen, \
                    mock.patch.object(notes, "watch", return_value=[]) as watch, \
                    mock.patch.object(Path, "is_file", return_value=True):
                notes.make_notes(video, include=("said",), output="txt")
                self.assertEqual((listen.call_count, watch.call_count), (1, 0))
                notes.make_notes(video, include=("screen",), output="txt")
                self.assertEqual((listen.call_count, watch.call_count), (1, 1))


class Graphics(unittest.TestCase):
    def test_a_card_that_fails_hands_the_work_back_to_the_processor(self):
        tried = []

        def model(folder, device, **more):
            tried.append(device)
            if device == "cuda":
                raise RuntimeError("no card")
            return mock.Mock(**{"transcribe.return_value": ([], mock.Mock(language="en")),
                                "detect_language.return_value": ("en", 1.0, [])})

        sound = mock.Mock(stdout="audio", returncode=0)
        with mock.patch("faster_whisper.WhisperModel", model), mock.patch.object(notes, "run", return_value=sound), \
                mock.patch.object(notes, "samples"):
            notes.listen(Path("a.mp4"), ".", gpu=True)
        self.assertEqual(tried, ["cuda", "cpu"])


class Hearing(unittest.TestCase):
    def heard(self, detected, **more):
        model = mock.Mock()
        model.detect_language.return_value = (detected, 1.0, [])
        model.transcribe.return_value = ([], mock.Mock(language=detected))
        with mock.patch.object(notes, "run", return_value=mock.Mock(stdout="audio", returncode=0)), \
                mock.patch.object(notes, "samples", return_value=[0] * 16000), \
                mock.patch("faster_whisper.WhisperModel", return_value=model):
            notes.listen(Path("a.mp4"), Path("."), **more)
        return model.transcribe.call_args.kwargs

    def test_javanese_is_not_picked_without_being_chosen(self):
        said = []
        self.assertEqual(self.heard("jw", javanese=lambda: said.append(True))["language"], "id")
        self.assertEqual(said, [True])
        self.assertEqual(self.heard("jw", keep_javanese=True)["language"], "jw")

    def test_chinese_is_asked_for_in_simplified_letters(self):
        self.assertIn("简体中文", self.heard("zh")["hotwords"])
        self.assertIsNone(self.heard("en")["hotwords"])


class Names(unittest.TestCase):
    def screens(self, *texts):
        return [{"lines": [text]} for text in texts]

    def test_a_name_shown_again_and_again_is_a_hint_and_everyday_words_are_not(self):
        shown = self.screens("Open Gauth now", "Gauth answers Please", "Ask Gauth Please", "Please wait Kenya",
                             "please", "Kenya")
        self.assertEqual(notes.names(shown), ["Gauth"])

    def test_a_word_the_speech_model_already_knows_is_not_a_name(self):
        shown = self.screens(*["Gauth Queen Update"] * 3)
        self.assertEqual(notes.names(shown, known=lambda word: word in {"Queen", "Update"}), ["Gauth"])

    def test_it_goes_to_the_speech_model(self):
        model = mock.Mock()
        model.detect_language.return_value = ("id", 1.0, [])
        model.transcribe.return_value = ([], mock.Mock(language="id"))
        with mock.patch.object(notes, "run", return_value=mock.Mock(stdout="audio", returncode=0)), \
                mock.patch.object(notes, "samples", return_value=[0] * 16000), \
                mock.patch("faster_whisper.WhisperModel", return_value=model):
            notes.listen(Path("a.mp4"), Path("."), names=["Gauth", "Quizlet"])
        self.assertEqual(model.transcribe.call_args.kwargs["hotwords"], "Gauth, Quizlet")


class ScreenNoise(unittest.TestCase):
    def test_single_keys_and_icons_are_not_screen_text(self):
        lines = ["Q", "{}", "* |", "8", "个", "Wx", "Gauth", "登录"]
        self.assertEqual([line for line in lines if notes.readable(line)], ["Wx", "Gauth", "登录"])
        self.assertTrue(all(map(notes.readable, ["5%", "$5", "5 €"])))  # a short figure is still a figure


class TryBigger(unittest.TestCase):
    def test_chinese_and_japanese_suggest_the_bigger_model(self):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder, "a.mp3")
            video.write_bytes(b"v")
            for spoken, expected in (("zh", [notes.TRY_BIGGER]), ("ja", [notes.TRY_BIGGER]), ("en", [])):
                warned = []
                with mock.patch.object(notes, "listen", return_value=([(0, "hello", 1)], spoken)), \
                        mock.patch.object(Path, "is_file", return_value=True):
                    notes.make_notes(video, warn=warned.append)
                self.assertEqual(warned, expected, spoken)


class Originals(unittest.TestCase):
    def test_the_translation_can_take_the_originals_place(self):
        screens = [({"time": 0, "lines": ["Login rules"]}, None)]
        page = notes.build("a", [(0, "Hello", 1)], screens, {"Hello": "Halo", "Login rules": "Aturan"}, originals=False)
        self.assertTrue("Halo" in page and "Aturan" in page)
        self.assertFalse("Hello" in page or "Login rules" in page or "*ID:*" in page)


class Singing(unittest.TestCase):
    def test_everything_is_listened_to_and_only_doubtful_noise_is_dropped(self):
        asked = {}

        def piece(text, no_speech, sureness):
            words = [mock.Mock(start=20, end=21, probability=0.9), mock.Mock(start=21, end=22, probability=0.9)]  # the piece itself claims 0 to 30
            return mock.Mock(text=text, start=0, end=30, words=words, no_speech_prob=no_speech, avg_logprob=sureness)

        pieces = [piece("sung over music", 0.83, -0.9), piece("quiet but clear", 0.95, -0.2), piece("made up", 0.95, -0.9)]
        model = mock.Mock()
        model.detect_language.return_value = ("id", 0.9, [])

        def transcribe(audio, **options):
            asked.update(options)
            return pieces, mock.Mock(language=options["language"])

        model.transcribe = transcribe
        sound = mock.Mock(stdout="audio", returncode=0)
        with mock.patch("faster_whisper.WhisperModel", return_value=model), \
                mock.patch.object(notes, "run", return_value=sound), mock.patch.object(notes, "samples"):
            speech, language = notes.listen(Path("a.mp4"), ".")
        self.assertEqual([text for _, text, _ in speech], ["sung over music", "quiet but clear"])
        self.assertEqual({(start, end) for start, _, end in speech}, {(20, 22)})  # timed by the words
        self.assertEqual((asked["vad_filter"], asked["language"], language), (False, "id", "id"))


class BothLanguages(unittest.TestCase):
    said = [(0, "Halo semua", 2), (2, "Server", 3)]
    other = {"Halo semua": "Hello everyone", "Server": "Server"}

    def test_text_keeps_the_original_with_the_translation_under_it(self):
        screens = [({"time": 0, "lines": ["Aturan masuk"]}, None)]
        self.assertEqual(notes.plain_text(self.said, screens, {**self.other, "Aturan masuk": "Login rules"}, originals=True),
                         "What's said\nHalo semua\nHello everyone\n\nServer\n\nWhat's on screen\nAturan masuk\nLogin rules\n")

    def test_a_subtitle_shows_both_and_an_unchanged_line_once(self):
        self.assertEqual(notes.subtitles(self.said, self.other, originals=True),
                         "1\n00:00:00,000 --> 00:00:02,000\nHalo semua\nHello everyone\n\n"
                         "2\n00:00:02,000 --> 00:00:03,000\nServer\n")

    def test_long_lines_stay_one_row_a_language_and_lose_no_words(self):
        said, other = " ".join(["satu"] * 40), " ".join(["one"] * 25)
        page = notes.subtitles([(0, said, 9)], {said: other}, originals=True)
        blocks = [block.split("\n")[2:] for block in page.strip().split("\n\n")]
        self.assertTrue(all(len(rows) <= 2 and all(len(row) <= 42 for row in rows) for rows in blocks))
        self.assertEqual(page.count("satu"), 40)
        self.assertGreaterEqual(page.count("one"), 25)


class Spacing(unittest.TestCase):
    def test_text_is_not_spaced_out_when_no_line_changed(self):
        self.assertEqual(notes.plain_text([(0, "a", 1), (1, "b", 2)], [], {"a": "a"}, originals=True), "a\nb\n")


class Headings(unittest.TestCase):
    def test_a_text_file_with_both_parts_names_each(self):
        screens = [({"time": 0, "lines": ["on the screen"]}, None)]
        self.assertEqual(notes.plain_text([(0, "spoken", 1)], screens, {}),
                         "What's said\nspoken\n\nWhat's on screen\non the screen\n")

    def test_a_single_part_has_no_heading(self):
        self.assertEqual(notes.plain_text([(0, "spoken", 1)], [], {}), "spoken\n")


class Doubtful(unittest.TestCase):
    def test_a_line_the_speech_model_was_unsure_of_is_noted(self):
        def piece(text, *sureness):
            words = [mock.Mock(start=0, end=1, probability=p) for p in sureness]
            return mock.Mock(text=text, start=0, end=1, words=words, no_speech_prob=0.0, avg_logprob=-0.2)

        model = mock.Mock()
        model.detect_language.return_value = ("en", 1.0, [])
        model.transcribe.return_value = ([piece("clear words", 0.95, 0.85), piece("mumbled words", 0.9, 0.3)],
                                         mock.Mock(language="en"))
        doubted = set()
        with mock.patch.object(notes, "run", return_value=mock.Mock(stdout="audio", returncode=0)), \
                mock.patch.object(notes, "samples", return_value=[0] * 16000), \
                mock.patch("faster_whisper.WhisperModel", return_value=model):
            notes.listen(Path("a.mp4"), Path("."), doubted=doubted)
        self.assertEqual(doubted, {"mumbled words"})

    def test_notes_and_text_files_mark_it_and_leave_clear_lines_alone(self):
        speech = [(0, "clear words", 1), (2, "mumbled words", 3)]
        page = notes.build("a", speech, [], include=("said",), doubted={"mumbled words"})
        self.assertIn("**0:02** mumbled words *(unsure)*", page)
        self.assertIn("**0:00** clear words\n", page)
        self.assertIn("speech model doubted", page)
        self.assertNotIn("doubted", notes.build("a", speech, [], include=("said",)))
        self.assertEqual(notes.plain_text(speech, [], {}, doubted={"mumbled words"}), "clear words\nmumbled words (unsure)\n")

    def test_the_mark_follows_a_line_that_its_translation_replaces(self):
        page = notes.build("a", [(0, "gumam", 1)], [], {"gumam": "mumble"}, target="en", include=("said",),
                           originals=False, doubted={"gumam"})
        self.assertIn("mumble *(unsure)*", page)


class LongCues(unittest.TestCase):
    def test_a_subtitle_leaves_the_picture_after_seven_seconds(self):
        self.assertEqual(notes.subtitles([(1, "sung slowly", 20)], {}), "1\n00:00:01,000 --> 00:00:08,000\nsung slowly\n")


class SummaryOnTop(unittest.TestCase):
    def test_notes_and_text_files_put_it_above_the_words_and_mark_it_as_machine_written(self):
        page = notes.build("a", [(0, "spoken", 1)], [], include=("said",), points=[("0:00", "A *point*")])
        self.assertLess(page.index("## Summary"), page.index("## What's said"))
        self.assertIn("Written by a local model.", page)
        self.assertIn("- A \\*point\\* (0:00)", page)
        self.assertEqual(notes.plain_text([(0, "spoken", 1)], [], {}, points=[("0:00", "A point")]),
                         "Summary\n- A point (0:00)\n\nWhat's said\nspoken\n")


class ExtendedSummary(unittest.TestCase):
    SPEECH = [(0, "we start with the plan", 3)]
    PARAGRAPHS = ["The video starts with a plan.", "1. Then the budget."]

    def test_paragraphs_sit_above_the_points_and_are_said_to_be_unchecked(self):
        page = notes.build("a", self.SPEECH, [], include=("said",), points=[("0:00", "The plan")],
                           synopsis=self.PARAGRAPHS)
        self.assertEqual(page.count("## Summary"), 1)
        self.assertIn("The paragraphs cite no times, so nothing checked them against the recording.", page)
        self.assertIn("\nThe video starts with a plan.\n\n1\\. Then the budget.\n\n- The plan (0:00)\n", page)
        alone = notes.build("a", self.SPEECH, [], include=("said",), synopsis=self.PARAGRAPHS)
        self.assertIn("Nothing checked these paragraphs against the recording", alone)

    def test_a_text_file_has_them_under_summary(self):
        text = notes.plain_text(self.SPEECH, [], {}, points=[("0:00", "The plan")], synopsis=["A plan.", "A budget."])
        self.assertTrue(text.startswith("Summary\nA plan.\n\nA budget.\n\n- The plan (0:00)\n\nWhat's said\n"), text)


class SeparateFiles(unittest.TestCase):
    class Summing:
        remark = ""

        def correct(self, speech, seen, doubted, *job):
            return speech, doubted

        def summary(self, *job):
            return [("0:00", "A point")]

        def synopsis(self, *job):
            return []

        def tidy(self, speech, translated, doubted, *job):
            return speech, translated, doubted

        def close(self):
            pass

    def made(self, folder, **more):
        video, picture = Path(folder, "a.mp4"), Path(folder, "shot.jpg")
        video.write_bytes(b"v")
        picture.write_bytes(b"j")
        look = {"time": 0, "lines": ["On the screen"], "pixels": bytes(1024), "picture": picture}
        with mock.patch.object(notes, "listen", return_value=([(0, "spoken words", 1)], "en")), \
                mock.patch.object(notes, "watch", return_value=[look]), \
                mock.patch.object(Path, "is_file", return_value=True):
            return notes.make_notes(video, split=True, **more)

    def test_each_part_gets_its_own_file_and_nothing_is_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            first = self.made(folder, local=self.Summing())
            again = self.made(folder, local=self.Summing())
            names = sorted(path.name for path in Path(folder).iterdir() if " - " in path.name)
            speech, screen, summary = (Path(folder, f"a - {part}.md").read_text(encoding="utf-8")
                                       for part in ("speech", "screen", "summary"))
        self.assertEqual((first.name, again.name), ("a - speech.md", "a (2) - speech.md"))
        self.assertEqual(names, [f"a{n} - {part}" for n in (" (2)", "")
                                 for part in ("screen-frames", "screen.md", "speech.md", "summary.md")])
        self.assertIn("spoken words", speech)
        self.assertNotIn("On the screen", speech)
        self.assertNotIn("A point", speech)
        self.assertIn("On the screen", screen)
        self.assertIn("](a%20-%20screen-frames/0-00.jpg)", screen)
        self.assertNotIn("spoken words", screen)
        self.assertIn("- A point (0:00)", summary)
        self.assertIn("Check it against the speech file.", summary)
        self.assertNotIn("spoken words", summary)

    def test_text_files_are_split_the_same_way_and_subtitles_are_not(self):
        with tempfile.TemporaryDirectory() as folder:
            self.made(folder, output="txt")
            said = Path(folder, "a - speech.txt").read_text(encoding="utf-8")
            shown = Path(folder, "a - screen.txt").read_text(encoding="utf-8")
            subtitles = self.made(folder, output="srt")
        self.assertEqual((said, shown, subtitles.name), ("spoken words\n", "On the screen\n", "a.srt"))

    def test_a_part_with_no_translated_line_does_not_say_it_has_one(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(notes.translate, "translate", return_value={"spoken words": "kata"}):
            self.made(folder, target="id")
            speech = Path(folder, "a - speech.md").read_text(encoding="utf-8")
            screen = Path(folder, "a - screen.md").read_text(encoding="utf-8")
        self.assertIn("machine translation", speech)
        self.assertNotIn("machine translation", screen)

    def test_one_part_alone_keeps_the_usual_name(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self.made(folder, include=("said",))
        self.assertEqual(path.name, "a.md")


class Lists(unittest.TestCase):
    def test_a_line_from_the_screen_cannot_start_a_list_of_its_own(self):
        for line, written in [("1. Check the owner", "1\\. Check the owner"), ("2) Again", "2\\) Again"),
                              ("- dash", "\\- dash"), ("+1 more", "+1 more"), ("2.4 GB", "2.4 GB")]:
            self.assertEqual(notes.escape(line), written)


class CardFailures(unittest.TestCase):
    def test_translation_moves_to_the_processor_when_the_card_fails(self):
        tried = []

        def translate(speech, screen, spoken, target, device="cpu", **more):
            tried.append(device)
            if device == "cuda":
                raise RuntimeError("no card")
            return {"hello": "halo"}

        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder, "a.mp4")
            video.write_bytes(b"v")
            with mock.patch.object(notes, "listen", return_value=([(0, "hello", 1)], "en")), \
                    mock.patch.object(notes, "card", return_value=(True, True, False)), \
                    mock.patch.object(notes, "find_libraries"), \
                    mock.patch.object(notes.translate, "translate", translate), \
                    mock.patch.object(Path, "is_file", return_value=True):
                made = notes.make_notes(video, target="id", include=("said",), output="txt", gpu=True, originals=False)
            self.assertEqual((tried, made.read_text(encoding="utf-8")), (["cuda", "cpu"], "halo\n"))

    def test_screen_reading_moves_to_the_processor_when_the_card_fails(self):
        tried = []

        class Reader:
            def __init__(self, **options):
                self.card = options.get("det_use_dml", False)
                tried.append("card" if self.card else "processor")

            def __call__(self, picture, **more):
                if self.card:
                    raise OSError("no DirectML")
                return [(None, "words", 0.9)], None

        def extract(*arguments, **more):
            from PIL import Image
            Image.new("RGB", (8, 8)).save(Path(arguments[-1]).parent / "00001.jpg")
            return mock.Mock(returncode=0)

        with tempfile.TemporaryDirectory() as work, mock.patch.object(notes, "run", extract), \
                mock.patch("rapidocr_onnxruntime.RapidOCR", Reader):
            looks = notes.watch(Path("a.mp4"), work, lambda *a: None, gpu=True)
        self.assertEqual((tried, looks[0]["lines"]), (["card", "processor"], ["words"]))


class SaveTo(unittest.TestCase):
    def test_a_chosen_folder_gets_the_file_instead_of_the_videos_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder, "a.mp4")
            video.write_bytes(b"v")
            with mock.patch.object(notes, "listen", return_value=([(0, "hello", 1)], "en")), \
                    mock.patch.object(Path, "is_file", return_value=True):
                made = notes.make_notes(video, include=("said",), output="txt", into=Path(folder, "mine"))
            self.assertEqual(made.resolve(), Path(folder, "mine", "a.txt").resolve())


class Files(unittest.TestCase):
    def test_earlier_notes_are_never_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder, "clip.mp4")
            self.assertEqual(notes.free_name(video), "clip")
            Path(folder, "clip.md").write_text("mine")
            Path(folder, "clip (2)-frames").mkdir()
            self.assertEqual(notes.free_name(video), "clip (3)")


if __name__ == "__main__":
    unittest.main()
