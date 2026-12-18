"""Preferences and the window's words in other languages. Run: python -m unittest"""
import ast
import hashlib
import itertools
import string
import tempfile
import tkinter as tk
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import app
import get_model
import notes
import ui_text

HERE = Path(__file__).resolve().parent


def fields(text):
    return sum(name is not None for _, name, _, _ in string.Formatter().parse(text))


def shown_texts():
    """Every fixed text the code hands to the window: t("..."), progress("...") and Problem("...")."""
    for name in ("app.py", "notes.py", "links.py"):
        if not (HERE / name).exists():  # the public copy has no links.py
            continue
        for node in ast.walk(ast.parse((HERE / name).read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) in (
                    "t", "progress", "Problem"):
                for part in ast.walk(node.args[0]) if node.args else []:
                    if isinstance(part, ast.Constant) and isinstance(part.value, str):
                        yield part.value


class TurboModel(unittest.TestCase):
    def test_the_app_and_the_download_name_the_same_model_and_files(self):
        folder, repo, revision, files = get_model.BETTER
        self.assertEqual((notes.BETTER.name, set(files)), (folder, set(notes.BETTER_FILES)))
        self.assertEqual(repo, "mobiuslabsgmbh/faster-whisper-large-v3-turbo")
        self.assertIn("preprocessor_config.json", files)  # without it the model is fed the wrong sound picture


class Ratings(unittest.TestCase):
    def test_each_language_has_a_colour_box_at_the_right_edge_and_a_mark_says_what_the_colours_mean(self):
        with tempfile.TemporaryDirectory() as folder:
            root = tk.Tk()
            root.withdraw()
            try:
                window = app.App(root, Path(folder))
                colours = {str(window.squares[rating]): window.squares[rating].get(0, 0) for rating in window.squares}
                window.open_languages()
                window.listing.update()  # places are known only once it is on screen
                for line in window.listed.values():  # the box keeps the same margin as the words
                    word, box = line.winfo_children()
                    edge = int(str(word.cget("borderwidth")))
                    left = word.winfo_x() + edge + int(str(word.cget("padx")))
                    right = line.winfo_width() - box.winfo_x() - box.winfo_width() + int(str(box.cget("borderwidth")))
                    self.assertEqual(right, left)
                shown = []
                for line in window.listed.values():
                    word, box = line.winfo_children()
                    shown.append((word.cget("text"), colours[str(box.cget("image"))], box.pack_info()["side"]))
                window.pick_language("Javanese")
                chosen = window.others["text"], window.listing
                window.show("options")
                window.show("colours")
                meanings = window.notes["colours"].winfo_manager()
            finally:
                root.destroy()
        green, yellow, red = (46, 125, 50), (224, 161, 0), (198, 40, 40)
        self.assertEqual(shown, [(name, colour, "right") for name, colour in (
            ("English", green), ("Indonesian", green), ("Chinese", yellow), ("Japanese", yellow), ("Javanese", red))])
        self.assertEqual((chosen, meanings), (("Javanese  ", None), "grid"))


class Untranslated(unittest.TestCase):
    def test_a_javanese_job_says_why_it_was_not_translated(self):
        with tempfile.TemporaryDirectory() as folder:
            root = tk.Tk()
            root.withdraw()
            try:
                window = app.App(root, Path(folder))
                window.language.set("Javanese")
                window.translate_to.set("en")
                window.videos = [Path(folder, "a.mp4")]
                with mock.patch.object(app.threading, "Thread") as thread, mock.patch.object(app, "localai", None):
                    window.start()
                asked, tips = thread.call_args.kwargs["args"][-1], window.why_untranslated
            finally:
                root.destroy()
        self.assertEqual((asked[0], tips), (None, "Javanese cannot be translated yet"))


class ListPlace(unittest.TestCase):
    def test_the_list_opens_above_its_button_when_there_is_no_room_below(self):
        self.assertEqual(app.list_top(100, 40, 200, 900), 140)
        self.assertEqual(app.list_top(800, 40, 200, 900), 600)


class RightClick(unittest.TestCase):
    def test_a_text_box_offers_copy_and_paste(self):
        with tempfile.TemporaryDirectory() as folder:
            root = tk.Tk()
            root.withdraw()
            try:
                app.App(root, Path(folder))
                bound = root.bind_class("TEntry", "<Button-3>")
                entry = app.ttk.Entry(root)
                menu = app.edit_menu(entry, str)
                offered = [(menu.entrycget(n, "label"), str(menu.entrycget(n, "state")))
                           for n in range(menu.index("end") + 1)]
                with mock.patch.object(entry, "event_generate") as sent:
                    menu.invoke(1)
                entry.state(["readonly"])
                locked = app.edit_menu(entry, str)
                allowed = [str(locked.entrycget(n, "state")) for n in range(2)]
            finally:
                root.destroy()
        self.assertTrue(bound)
        self.assertEqual(offered, [("Copy", "normal"), ("Paste", "normal")])
        sent.assert_called_once_with("<<Paste>>")
        self.assertEqual(allowed, ["normal", "disabled"])

    def test_a_link_in_the_history_can_go_back_into_the_link_box(self):
        def offered(window, link):
            window.past = [{"link": link, "notes": "a.md"}]
            window.list.delete(0, "end")
            window.list.insert("end", link)
            with mock.patch.object(app.tk.Menu, "tk_popup", autospec=True) as popup:
                window.history_menu(mock.Mock(y=0, x_root=0, y_root=0))
            menu = popup.call_args.args[0]
            return menu, [menu.entrycget(n, "label") for n in range(menu.index("end") + 1)]

        with tempfile.TemporaryDirectory() as folder:
            root = tk.Tk()
            root.withdraw()
            try:
                window = app.App(root, Path(folder))
                menu, labels = offered(window, "https://example.org/a")
                if app.links:  # the public copy has no link box to put it in
                    menu.invoke("Use link")
                box = window.link.get()
                _, for_a_file = offered(window, "C:/videos/a.mp4")
            finally:
                root.destroy()
        usual = ["Open file", "Open folder", "Copy address"]
        self.assertEqual((labels, box), (usual + ["Use link"], "https://example.org/a") if app.links else (usual, ""))
        self.assertEqual(for_a_file, usual)


class FileForEachPart(unittest.TestCase):
    def test_the_tick_is_kept_reaches_the_job_and_shares_the_columns_above_it(self):
        with tempfile.TemporaryDirectory() as folder:
            root = tk.Tk()
            root.geometry("+-3000+0")  # places are worked out only for a window that is on a screen
            try:
                window = app.App(root, Path(folder))
                window.show("options")
                window.show("preferences")
                root.update()
                x = lambda widget: widget.winfo_rootx()
                columns = (x(window.save_ticks["md"]) == x(window.include_ticks["said"]) == x(window.split_tick),
                           x(window.save_ticks["txt"]) == x(window.include_ticks["screen"]))
                window.show("split")  # the ⓘ beside the tick
                shown = window.notes["split"].winfo_manager()
                before = window.split.get()
                window.split_tick.invoke()
                window.videos = [Path(folder, "a.mp4")]
                with mock.patch.object(app.threading, "Thread") as thread:
                    window.start()
                asked = thread.call_args.kwargs["args"][4]["split"]
                kept = app.read_settings(Path(folder))["separate_files"]
            finally:
                root.destroy()
        self.assertEqual((columns, shown), ((True, True), "grid"))
        self.assertEqual((before, asked, kept), (False, True, True))


class Words(unittest.TestCase):
    def test_every_text_has_all_app_languages(self):
        found = set(shown_texts()) | set(notes.LANGUAGES) | {text for pair in app.OUTPUTS.values() for text in pair}
        found |= set(app.INCLUDES.values())
        found |= {"How it works", "Licences", "GitHub", "Check for updates", "FAQ", "Copy", "Paste", "Use link"}
        found |= {app.card_notice(*state) for state in itertools.product((True, False), repeat=3)}
        found |= set(app.unavailable(None, [Path("a.mp3")]).values())
        found |= {app.javanese_blocked("jw", None, True), app.javanese_blocked("jw", "gemma-4", False)}
        found |= {notes.MAYBE_JAVANESE, notes.NO_JAVANESE, notes.TRY_BIGGER} | set(app.MEANINGS.values())
        self.assertGreater(len(found), 30)
        self.assertEqual(found - set(ui_text.TEXT), set())

    def test_translations_keep_the_places_for_values(self):
        for text, others in ui_text.TEXT.items():
            self.assertEqual(len(others), len(ui_text.COLUMNS))
            for other in others:
                with self.subTest(text=text, other=other):
                    self.assertEqual(fields(other), fields(text))

    def test_a_text_is_worded_in_the_chosen_language(self):
        self.assertEqual(ui_text.say("en", "Saved {}", "a.md"), "Saved a.md")
        self.assertEqual(ui_text.say("ja", "Saved {}", "a.md"), "a.md を保存しました")
        self.assertEqual(ui_text.say("ja", "Not listed"), "Not listed")
        self.assertEqual(ui_text.say("id", "Make notes"), "Buat catatan")

    def test_each_app_language_has_its_column(self):
        self.assertEqual(set(ui_text.APP_LANGUAGES), {"en", *ui_text.COLUMNS})


class Preferences(unittest.TestCase):
    def test_saved_choices_come_back_and_damage_falls_back(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            plain = {"app_language": "en", "better_speech": False, "video_language": "Detect automatically",
                     "translate_to": None, "save_as": ["md", "txt", "srt"], "output": "md", "include": ["said", "screen"],
                     "use_gpu": True, "keep_original": True, "keep_videos": True,
                     "keep_pictures": True, "separate_files": False, "asked_models": False, "notes_folder": None}
            self.assertEqual(app.read_settings(folder), plain)
            chosen = {"app_language": "jv", "better_speech": True, "video_language": "Japanese",
                      "translate_to": "en", "save_as": ["txt", "srt"], "output": "srt", "include": ["screen"],
                      "use_gpu": False, "keep_original": False, "keep_videos": False,
                      "keep_pictures": False, "separate_files": True, "asked_models": True, "notes_folder": str(folder / "mine")}
            app.write_settings(folder, chosen)
            self.assertEqual(app.read_settings(folder), chosen)
            wrong = ('{"app_language": "xx", "better_speech": "yes", "video_language": "Latin", "translate_to": "jv", '
                     '"save_as": ["exe"], "output": "exe", "include": [], "keep_videos": "no", "notes_folder": "not/a/full/path"}')
            for damaged in ["{not json", "[]", wrong, '{"video_language": [], "save_as": 5, "notes_folder": 5}']:
                (folder / "data" / "settings.json").write_text(damaged, encoding="utf-8")
                self.assertEqual(app.read_settings(folder), plain, damaged)

    def test_the_old_indonesian_tick_and_an_unticked_format_carry_over(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "data").mkdir()
            Path(folder, "data", "settings.json").write_text('{"indonesian": true, "save_as": ["srt"], "output": "md"}')
            saved = app.read_settings(Path(folder))
            self.assertEqual((saved["translate_to"], saved["save_as"], saved["output"]), ("id", ["srt"], "srt"))


class FirstLaunch(unittest.TestCase):
    def test_the_download_is_offered_once_and_not_on_every_launch(self):
        with tempfile.TemporaryDirectory() as folder:
            window = mock.Mock(settings={"asked_models": False}, folder=Path(folder))
            app.App.first_offer(window)
            app.App.first_offer(window)
            window.offer_models.assert_called_once_with()
            self.assertTrue(app.read_settings(Path(folder))["asked_models"])


class ModelsFolder(unittest.TestCase):
    def test_the_built_program_keeps_models_outside_itself_and_takes_earlier_ones_along(self):
        with tempfile.TemporaryDirectory() as folder:
            program, local = Path(folder, "app"), Path(folder, "local")
            (program / "models").mkdir(parents=True)
            (program / "models" / "checked").write_text("x")
            found = app.home.models_folder(program, str(local), built=True)
            self.assertEqual(found, local / "Crumbnote" / "models")
            self.assertEqual((found / "checked").read_text(), "x")
            self.assertFalse((program / "models").exists())
            self.assertEqual(app.home.models_folder(Path(folder, "newer"), str(local), built=True), found)

    def test_from_source_the_models_stay_beside_the_code(self):
        self.assertEqual(app.home.models_folder(Path("here"), "local", built=False), Path("here", "models"))


class BiggerModel(unittest.TestCase):
    def test_it_is_used_only_after_its_files_passed_their_check(self):
        import get_model
        with tempfile.TemporaryDirectory() as folder:
            better = Path(folder, "medium")
            better.mkdir()
            for name in notes.BETTER_FILES:
                (better / name).write_bytes(b"junk")
            with mock.patch.object(notes, "BETTER", better):
                self.assertFalse(notes.have_better())  # a download cancelled before the check leaves this
                files = {name: hashlib.sha256(b"junk").hexdigest() for name in notes.BETTER_FILES}
                with mock.patch.object(get_model, "MODELS", Path(folder)), \
                        mock.patch.object(get_model, "snapshot_download"):
                    get_model.get("medium", "repo", "rev", files)
                    self.assertTrue(notes.have_better())
                    with self.assertRaises(SystemExit):
                        get_model.get("medium", "repo", "rev", dict.fromkeys(notes.BETTER_FILES, "0" * 64))
                self.assertFalse(notes.have_better())


class LocalModelWarning(unittest.TestCase):
    def test_the_window_says_when_the_local_model_did_not_help(self):
        shown = []
        window = mock.Mock(closing=False, t=lambda text, *values: text.format(*values))
        window.tell = lambda message, bad=False: shown.append((message(), bad))
        app.App.finish(window, [Path("a.srt")], [], remark="The local model did not run.")
        app.App.finish(window, [Path("a.srt")], [])
        self.assertEqual(shown, [("Saved a.srt\nThe local model did not run.", True), ("Saved a.srt", False)])


class Grayed(unittest.TestCase):
    def test_only_what_cannot_be_used_is_grayed_and_each_says_why(self):
        self.assertEqual(app.unavailable(None, [Path("a.mp4")]), {"originals": "Choose Translate to first"})
        self.assertEqual(app.unavailable("id", [Path("a.ogg"), Path("b.MP3")]), {"screen": "Audio has no screen"})
        self.assertEqual(app.unavailable("id", [Path("a.ogg"), Path("b.mp4")]), {})
        self.assertEqual(app.unavailable("id", []), {})
        self.assertEqual(app.unavailable("en", [], app.javanese_blocked("jw", None, True)),
                         {"translate": "Javanese cannot be translated yet"})
        self.assertEqual(app.unavailable("en", [], app.javanese_blocked("jw", "gemma-4-e4b", False)),
                         {"translate": "Tick Bigger speech model to translate Javanese"})
        self.assertIsNone(app.javanese_blocked("jw", "gemma-4-e4b", True))
        self.assertIsNone(app.javanese_blocked("id", None, False))


class DataFolder(unittest.TestCase):
    def test_files_from_an_earlier_version_move_into_data_and_newer_ones_are_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "settings.json").write_text("old settings")
            (folder / "history.json").write_text("old history")
            (folder / "notes.md").write_text("mine")
            (folder / "data").mkdir()
            (folder / "data" / "history.json").write_text("new history")
            app.history.tidy(folder)
            self.assertEqual((folder / "data" / "settings.json").read_text(), "old settings")
            self.assertEqual((folder / "data" / "history.json").read_text(), "new history")
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ["data", "history.json", "notes.md"])


@unittest.skipUnless(app.links, "this copy has no link pasting")
class Videos(unittest.TestCase):
    def left_behind(self, keep, already_there=False, fails=False):
        """Makes notes from a link and says whether the video is still there afterwards."""
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder, "a.mp4")
            video.write_bytes(b"v")

            def make_notes(path, *rest, **more):
                if fails:
                    raise notes.Cancelled
                return path.with_suffix(".md")

            with mock.patch.object(app.links, "download", return_value=(video, not already_there)), \
                    mock.patch.object(app.notes, "make_notes", make_notes):
                try:
                    app.notes_from_link("link", Path(folder), keep, None, None)
                except notes.Cancelled:
                    pass
            return video.exists()

    def test_a_downloaded_video_is_deleted_only_when_asked(self):
        self.assertTrue(self.left_behind(keep=True))
        self.assertFalse(self.left_behind(keep=False))
        self.assertFalse(self.left_behind(keep=False, fails=True))

    def test_a_video_that_was_already_there_is_never_deleted(self):
        self.assertTrue(self.left_behind(keep=False, already_there=True))


class Card(unittest.TestCase):
    def test_the_notice_says_what_the_card_will_and_will_not_do(self):
        self.assertIn("speech and screen", app.card_notice(nvidia=True, speech=True, screen=True))
        self.assertIn("setup_app.py --gpu", app.card_notice(nvidia=True, speech=False, screen=False))
        for screen in (True, False):
            self.assertIn("needs NVIDIA", app.card_notice(nvidia=False, speech=False, screen=screen))


class Blocked(unittest.TestCase):
    def test_a_folder_that_cannot_be_written_does_not_stop_the_app(self):
        with mock.patch.object(Path, "write_text", side_effect=PermissionError), \
                tempfile.TemporaryDirectory() as folder:
            app.write_settings(Path(folder), {"app_language": "en"})
            app.history.remember(Path(folder), "a.mp4", "a.md")


class Unpacking(unittest.TestCase):
    def test_a_translation_model_cut_off_while_unpacking_is_not_taken_as_whole(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(get_model, "MODELS", Path(folder)):
            package = Path(folder, "package.zip")
            with zipfile.ZipFile(package, "w") as archive:
                for name in get_model.TAKEN:
                    archive.writestr("translate-en_id-1_9/" + name, "whole")
            real = Path.write_bytes

            def stopped_halfway(path, data):
                real(path, data[:2])
                if "model.bin" in path.name:
                    raise KeyboardInterrupt

            with mock.patch.object(Path, "write_bytes", stopped_halfway), self.assertRaises(KeyboardInterrupt):
                get_model.unpack(package, Path(folder, "en-id"))
            self.assertFalse(Path(folder, "en-id", "model", "model.bin").exists())


class Built(unittest.TestCase):
    """The app as one program, with no Python beside it."""

    def test_models_are_fetched_by_running_the_program_itself(self):
        with mock.patch.object(app.home, "FROZEN", True):
            self.assertEqual(app.model_command("better-speech")[1:], ["--get-model", "better-speech"])
        self.assertTrue(app.model_command()[1].endswith("get_model.py"))

    def test_models_count_as_ready_only_after_they_passed_their_check(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(get_model, "MODELS", Path(folder)):
            self.assertFalse(get_model.ready())
            for path in get_model.needed():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"x")
            self.assertFalse(get_model.ready())
            (Path(folder) / "checked").write_text("ok")
            self.assertTrue(get_model.ready())
            (Path(folder) / "small" / "model.bin").unlink()
            self.assertFalse(get_model.ready())

    def test_a_built_app_does_not_send_anyone_to_the_setup_command(self):
        self.assertNotIn("setup_app", app.card_notice(True, False, True, built=True))


class Progress(unittest.TestCase):
    def test_the_bar_knows_how_far_each_step_has_got(self):
        self.assertEqual(app.share_of("Reading the screen ({} of {})", (30, 120)), 0.25)
        self.assertEqual(app.share_of("Listening to the video ({}%)", (40,)), 0.4)
        self.assertIsNone(app.share_of("Translating", ()))

    def test_a_download_is_measured_by_what_has_arrived_and_never_reads_done_early(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "small", ".cache").mkdir(parents=True)
            Path(folder, "small", ".cache", "model.incomplete").write_bytes(b"x" * 250)
            self.assertEqual(app.arrived(Path(folder), 1000), 0.25)
            Path(folder, "small", "model.bin").write_bytes(b"x" * 5000)
            self.assertEqual(app.arrived(Path(folder), 1000), 0.99)


class About(unittest.TestCase):
    def test_only_links_that_lead_somewhere_are_offered(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "LICENSE").write_text("x")
            self.assertEqual(app.about_links(Path(folder), page=None), [("Licences", Path(folder, "LICENSE"))])
            Path(folder, "TECHNICAL.md").write_text("x")
            Path(folder, "licenses").mkdir()
            found = app.about_links(Path(folder), page="https://example.org/crumbnote")
            self.assertEqual(found, [("How it works", Path(folder, "TECHNICAL.md")),
                                     ("Licences", Path(folder, "licenses")),
                                     ("GitHub", "https://example.org/crumbnote"),
                                     ("Check for updates", "https://example.org/crumbnote/releases/latest"),
                                     ("FAQ", "https://example.org/crumbnote/blob/main/FAQ.md")])


class Listening(unittest.TestCase):
    def test_the_small_model_is_not_told_that_speech_is_javanese(self):
        self.assertIsNone(notes.listen_as("jw", better=False))
        self.assertEqual(notes.listen_as("jw", better=True), "jw")
        self.assertEqual(notes.listen_as("ja", better=False), "ja")


if __name__ == "__main__":
    unittest.main()
