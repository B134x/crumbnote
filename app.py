"""The window: paste a link or choose videos, make notes."""
import contextlib
import ctypes
import json
import os
import subprocess
import sys
import threading
import time
import webbrowser
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, font, messagebox, ttk

import history
import home
import notes
import translate
import ui_text

try:
    import links
except ImportError:  # a copy without links.py works on saved videos only
    links = None
try:
    import localai
except ImportError:  # only the owner's copy has the local model setting
    localai = None

EDGE, INK, SOFT = "#cccccc", "#111111", "#f2f2f2"
QUIET, BAD = "#555555", "#b00020"
FAINT = "#9a9a9a"  # the words in a grayed field
MARK = "#b7860b"  # a yellow dark enough to see on white
MARK_WORDS = "#8a6508"  # the same, darker: words need more contrast than a square does
ASSETS = Path(__file__).resolve().parent / "assets"
# What can be made: its line in the list by the button, what the button then says, and its tick under Save as.
OUTPUTS = {"md": ("Notes (.md)", "Make notes", "Notes"), "txt": ("Text (.txt)", "Make text", "Text"),
           "srt": ("Subtitles (.srt)", "Make subtitles", "Subtitles")}
# What the model downloads add up to, to say how far they have got.
MODEL_BYTES, BETTER_BYTES = 1_070_000_000, 1_530_000_000
# What a file can hold, ticked under Include.
INCLUDES = {"said": "Speech", "screen": "Screen"}
UNRELIABLE = ("jw",)  # speech languages that did badly in testing


def open_path(path):
    """Opens a file or folder with whatever this computer uses for it."""
    try:
        if sys.platform == "win32":
            os.startfile(path)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])
    except OSError:  # no program is set for .md files: show the folder instead
        if path != path.parent and path.is_file():
            open_path(path.parent)


def read_settings(folder):
    """The saved preferences. Anything missing or damaged falls back to the plain choice."""
    try:
        saved = dict(json.loads((history.data(folder) / "settings.json").read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        saved = {}

    def one_of(key, allowed, otherwise):
        return saved.get(key) if saved.get(key) in list(allowed) else otherwise

    where = saved.get("notes_folder")
    offered = saved.get("save_as")
    offered = [key for key in OUTPUTS if isinstance(offered, list) and key in offered] or list(OUTPUTS)
    before = "id" if saved.get("indonesian") is True else None  # the tick box this list replaced
    held = saved.get("include")
    held = [key for key in INCLUDES if isinstance(held, list) and key in held] or list(INCLUDES)
    return {"app_language": one_of("app_language", ui_text.APP_LANGUAGES, "en"),
            "better_speech": saved.get("better_speech") is True,
            "video_language": one_of("video_language", notes.LANGUAGES, next(iter(notes.LANGUAGES))),
            "translate_to": one_of("translate_to", translate.TARGETS, before),
            "save_as": offered,
            "output": one_of("output", offered, offered[0]),
            "include": held,
            "use_gpu": saved.get("use_gpu") is not False,
            "keep_original": saved.get("keep_original") is not False,
            "keep_videos": saved.get("keep_videos") is not False,
            "keep_pictures": saved.get("keep_pictures") is not False,
            "asked_models": saved.get("asked_models") is True,
            "notes_folder": where if isinstance(where, str) and Path(where).is_absolute() else None}


def write_settings(folder, settings):
    """Saving is a convenience: Windows can block writing to Documents, and the app must carry on."""
    with contextlib.suppress(OSError):
        history.data(folder).mkdir(parents=True, exist_ok=True)
        (history.data(folder) / "settings.json").write_text(json.dumps(settings, indent=1), encoding="utf-8")


def model_command(*names):
    """How the model downloader is run: as its own program, so this one can keep downloading switched off."""
    if home.FROZEN:
        return [sys.executable, "--get-model", *names]
    return [sys.executable, str(home.HOME / "get_model.py"), *names]


def card_notice(nvidia, speech, screen, built=False):
    """What the graphics card switch will and will not do on this computer."""
    if built and screen and not speech:  # the built program ships without NVIDIA's libraries
        return "Screen only. Speech uses the processor."
    if speech and screen:
        return "Used for speech and screen."
    if speech:
        return "Speech only. For screen too, run: setup_app.py --gpu"
    if nvidia:
        return "Not set up. Run: setup_app.py --gpu"
    if screen:
        return "Screen only. Speech needs NVIDIA."
    return "Speech needs NVIDIA. For screen on AMD or Intel, run: setup_app.py --gpu"


def share_of(text, values):
    """How far a step has got, from 0 to 1, or None when it cannot tell."""
    if "{} of {}" in text:
        return values[0] / max(values[1], 1)
    if "({}%)" in text:
        return values[0] / 100
    return None


def arrived(folder, expected, before=0):
    """The share of a download that is on disk. It stops short of 1: only the check at the end says done."""
    size = 0
    for file in folder.rglob("*"):
        with contextlib.suppress(OSError):  # a part file can be renamed while it is being counted
            if file.is_file():
                size += file.stat().st_size
    return min(0.99, max(0, size - before) / expected)


def unavailable(translate_to, videos):
    """{control: reason} for what cannot do anything with the present choices; those are grayed."""
    blocked = {}
    if not translate_to:
        blocked["originals"] = "Choose Translate to first"
    if videos and all(video.suffix.lower() in notes.AUDIO_TYPES for video in videos):
        blocked["screen"] = "Audio has no screen"
    return blocked


def why(beside, below):
    """A small mark that shows why the control next to it is grayed. Returns set(reason or None): the mark is
    there only while there is a reason. beside takes the mark and below the words, both placed with pack."""
    ttk.Frame(below, height=1).pack()  # without it Tk keeps the room of the words after they are gone
    words = ttk.Label(below, style="Quiet.TLabel")
    mark = ttk.Button(beside, text="ⓘ", width=0, style="Info.TButton",
                      command=lambda: words.pack_forget() if words.winfo_manager() else words.pack(anchor="w"))

    def set_reason(reason):
        if reason:
            words["text"] = reason
            mark.pack(side="left", anchor="n")
        else:
            mark.pack_forget()
            words.pack_forget()

    return set_reason


def about_links(folder, page=home.PAGE):
    """The links in About, as (label, file or address). A link with nothing behind it is left out."""
    def first(*names):
        return next((folder / name for name in names if (folder / name).exists()), None)

    links_to = [("How it works", first("TECHNICAL.md", "share/TECHNICAL.md")),
                ("Licences", first("licenses", "LICENSE")), ("GitHub", page)]
    if page:
        links_to.append(("Check for updates", page + "/releases/latest"))  # opened on a click, never by itself
        links_to.append(("FAQ", page + "/blob/main/FAQ.md"))
    return [(label, target) for label, target in links_to if target]


def notes_from_link(link, folder, keep_video, stop, progress, *choices, **more):
    """Downloads a link into folder and makes its notes. choices and more are passed on to make_notes."""
    video, new = links.download(link, folder, stop)
    try:
        return notes.make_notes(video, progress, *choices, stop=stop, **more)
    finally:
        if new and not keep_video:  # never a video that was there before
            with contextlib.suppress(OSError):
                video.unlink()


def set_icon(root):
    """The bread mark instead of the toolkit's feather."""
    if sys.platform == "win32":
        root.iconbitmap(default=str(ASSETS / "logo.ico"))
    else:
        root.iconphoto(True, tk.PhotoImage(master=root, file=ASSETS / "logo.png"))


def plain_white(root):
    style = ttk.Style(root)
    style.theme_use("clam")  # the one built-in theme that takes colours on every system
    style.configure("TSeparator", background=EDGE)
    root.configure(background="white")
    style.configure(".", background="white", foreground=INK)
    # "Chosen" outlines whichever control holds the current video language.
    for prefix, fill, edge in (("", "white", EDGE), ("Chosen.", SOFT, INK)):
        for name in (prefix + "TButton", prefix + "TMenubutton"):
            style.configure(name, padding=(12, 6), anchor="center", relief="raised", background=fill,
                            bordercolor=edge, lightcolor=fill, darkcolor=fill, arrowcolor=INK)
            style.map(name, **{part: [("disabled", "white"), ("active", SOFT)]
                               for part in ("background", "lightcolor", "darkcolor")})
    style.configure("Corner.TButton", padding=(8, 0))
    # A heading that opens and closes its group: words on the left, no box around them.
    style.configure("Section.TButton", padding=(0, 5), anchor="w", relief="flat", bordercolor="white",
                    lightcolor="white", darkcolor="white")
    style.map("Section.TButton", **{part: [("active", SOFT)] for part in
                                    ("background", "lightcolor", "darkcolor", "bordercolor")})
    # A small mark raised beside what it explains, like the n in x^n.
    small = font.nametofont("TkDefaultFont").actual()
    style.configure("Info.TButton", padding=0, relief="flat", font=(small["family"], small["size"] - 1),
                    foreground=QUIET, bordercolor="white", lightcolor="white", darkcolor="white")
    style.map("Info.TButton", **{part: [("active", "white")] for part in
                                 ("background", "lightcolor", "darkcolor", "bordercolor")})
    for name, fill, edge, words in (("TCombobox", "white", EDGE, INK), ("Chosen.TCombobox", SOFT, INK, INK),
                                    ("Marked.Chosen.TCombobox", SOFT, INK, MARK_WORDS)):
        style.configure(name, padding=(10, 6), foreground=words, fieldbackground=fill, background=fill,
                        bordercolor=edge, lightcolor=fill, darkcolor=fill, arrowcolor=INK,
                        arrowsize=round(root.winfo_fpixels("1i") / 8))  # grows with the screen's scaling
        # A read-only list otherwise keeps a coloured highlight and border after a choice.
        style.map(name, fieldbackground=[("readonly", fill)], background=[("active", SOFT), ("readonly", fill)],
                  selectbackground=[("readonly", fill)], selectforeground=[("readonly", words)],
                  foreground=[("disabled", FAINT), ("readonly", words)], bordercolor=[("focus", edge)],
                  lightcolor=[("focus", fill)])
    # The narrow arrow beside the main button. It holds no text: letters would show through the arrow.
    style.configure("Split.TCombobox", padding=(0, 6), foreground="white", fieldbackground="white", background="white",
                    bordercolor=EDGE, lightcolor="white", darkcolor="white", arrowcolor=INK,
                    arrowsize=round(root.winfo_fpixels("1i") / 8))
    style.map("Split.TCombobox", fieldbackground=[("readonly", "white")], background=[("active", SOFT), ("readonly", "white")],
              selectbackground=[("readonly", "white")], selectforeground=[("readonly", "white")],
              foreground=[("readonly", "white")], bordercolor=[("focus", EDGE)], lightcolor=[("focus", "white")])
    style.layout("Split.TCombobox", [("Combobox.downarrow", {"sticky": "nsew"})])
    for option, value in (("background", "white"), ("selectBackground", SOFT), ("selectForeground", INK)):
        root.option_add("*TCombobox*Listbox." + option, value)
    style.configure("TProgressbar", background=INK, troughcolor=SOFT, bordercolor=EDGE, lightcolor=INK, darkcolor=INK)
    # A mouse click leaves no focus box behind; moving with Tab still shows where you are.
    for kind in ("TButton", "TCheckbutton"):
        root.bind_class(kind, "<Button-1>", "%W instate !disabled { %W state pressed }")
    style.map("TCheckbutton", background=[("active", "white")])
    style.configure("TCheckbutton", indicatorsize=round(root.winfo_fpixels("1i") / 9), indicatormargin=(0, 0, 6, 0))
    style.configure("TEntry", padding=6, fieldbackground="white", bordercolor=EDGE, lightcolor="white")
    style.map("TEntry", fieldbackground=[("readonly", "white"), ("disabled", "white")],
              foreground=[("disabled", FAINT), ("readonly", QUIET)])
    style.configure("Quiet.TLabel", foreground=QUIET)


def dropdown(parent, labels, chosen, marked=()):
    """A list to pick one from, which a second click closes. chosen(number) is told what was picked."""
    box = ttk.Combobox(parent, values=labels, state="readonly", width=18)

    def picked(event):
        box.selection_clear()
        chosen(box.current())

    box.bind("<<ComboboxSelected>>", picked)
    box.bind("<MouseWheel>", lambda event: "break")  # scrolling over it must not change the choice
    if marked:  # the list has to be filled before single lines of it can be coloured
        rows = f"{parent.tk.call('ttk::combobox::PopdownWindow', box)}.f.l"
        parent.tk.call("ttk::combobox::ConfigureListbox", box)
        for number in marked:
            parent.tk.call(rows, "itemconfigure", number, "-foreground", MARK_WORDS, "-selectforeground", MARK_WORDS)
    return box


class App:
    def __init__(self, root, folder=notes.FOLDER):
        self.root, self.folder, self.videos, self.made, self.busy, self.past = root, folder, [], None, False, []
        history.tidy(folder)  # before anything reads them
        self.settings, self.open, self.downloading = read_settings(folder), set(), None
        root.title("Crumbnote")
        set_icon(root)
        root.resizable(False, False)
        self.scale = root.winfo_fpixels("1i") / 96  # display scaling, such as 1.5 for 150%
        plain_white(root)
        size = round(8 * self.scale)
        self.mark = tk.PhotoImage(master=root, width=size, height=size)  # the "less reliable" square
        self.mark.put(MARK, to=(0, 0, size, size))
        self.link = tk.StringVar(root)
        self.language = tk.StringVar(root, self.settings["video_language"])
        self.translate_to = tk.StringVar(root, self.settings["translate_to"] or "")
        self.output = tk.StringVar(root, self.settings["output"])
        self.saves = {key: tk.BooleanVar(root, key in self.settings["save_as"]) for key in OUTPUTS}
        self.includes = {key: tk.BooleanVar(root, key in self.settings["include"]) for key in INCLUDES}
        self.keep = tk.BooleanVar(root, self.settings["keep_videos"])
        self.pictures = tk.BooleanVar(root, self.settings["keep_pictures"])
        self.gpu = tk.BooleanVar(root, self.settings["use_gpu"])
        self.originals = tk.BooleanVar(root, self.settings["keep_original"])
        self.stop, self.closing = threading.Event(), False
        self.app_language = tk.StringVar(root, self.settings["app_language"])
        self.better = tk.BooleanVar(root, self.settings["better_speech"] and notes.have_better())
        self.message = lambda: self.t("Paste a link or choose a file.") if links else self.t("Choose a file.")
        self.frame = self.began = self.share = self.about_window = None
        self.bad = False
        self.draw()
        self.link.trace_add("write", lambda *changes: self.link_typed())
        for choice in (self.language, self.translate_to, self.output, self.keep, self.pictures, self.gpu, self.originals):
            choice.trace_add("write", lambda *changes: self.remember_choices())
        root.protocol("WM_DELETE_WINDOW", self.close)
        if home.FROZEN:
            root.after(300, self.first_offer)  # once the window is up

    def first_offer(self):
        """Offers the download on the first launch only. After that, Make notes asks when it needs them."""
        if not self.settings["asked_models"]:
            self.settings["asked_models"] = True
            write_settings(self.folder, self.settings)
            self.offer_models()

    def t(self, text, *values):
        return ui_text.say(self.app_language.get(), text, *values)

    def draw(self):
        """Builds the whole window, again whenever the app language changes."""
        if self.about_window and self.about_window.winfo_exists():
            self.about_window.destroy()
        if self.frame:
            self.frame.destroy()
        self.frame = frame = ttk.Frame(self.root, padding=20)
        frame.grid()

        frame.columnconfigure((0, 1), weight=1, uniform="half")

        asking = ttk.Label(frame, text=self.t("Paste a link"))
        asking.grid(row=0, column=0, columnspan=2, sticky="w")
        entry = ttk.Entry(frame, textvariable=self.link, width=52)
        entry.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        entry.bind("<Return>", lambda event: self.start())
        entry.focus_set()
        self.choose = ttk.Button(frame, text=self.t("Choose file…"), command=self.pick)
        self.choose.grid(row=2, column=0, sticky="ew", padx=(0, 4), pady=(8, 0))
        making = ttk.Frame(frame)  # the button, and beside it the list of what it can make
        making.grid(row=2, column=1, sticky="nsew", padx=(4, 0), pady=(8, 0))
        making.columnconfigure(0, weight=1)
        making.rowconfigure(0, weight=1)
        self.make = ttk.Button(making, command=self.start)
        self.make.grid(row=0, column=0, sticky="nsew")
        self.formats = dropdown(making, [], lambda number: self.output.set(self.offered()[number]))
        self.formats.configure(width=0, style="Split.TCombobox", postcommand=self.widen_formats)
        self.formats.grid(row=0, column=1, sticky="ns")
        self.root.update_idletasks()
        width = entry.winfo_reqwidth()  # the window keeps this width with or without the link box
        if not links:
            asking.grid_remove()
            entry.grid_remove()

        above = ttk.Frame(frame)
        above.grid(row=3, column=0, columnspan=2, sticky="ew")
        ttk.Frame(above, height=1).pack()  # without it Tk keeps the room of whatever was last shown here
        self.picked = ttk.Frame(above)  # the videos still chosen, ready to make something else from
        self.named = ttk.Label(self.picked, wraplength=width - round(40 * self.scale))
        self.named.pack(side="left")
        ttk.Button(self.picked, text="✕", width=0, style="Corner.TButton", command=self.deselect).pack(
            side="right")
        self.summary = ttk.Label(above, style="Quiet.TLabel", wraplength=width)  # choices tucked away

        self.status = ttk.Label(frame, text=self.message(), wraplength=width, foreground=BAD if self.bad else INK)
        self.status.grid(row=4, column=0, columnspan=2, sticky="w", pady=(14, 0))

        self.activity = ttk.Frame(frame)  # moves while something is being worked on
        self.activity.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        self.activity.columnconfigure(0, weight=1)
        self.bar = ttk.Progressbar(self.activity, mode="indeterminate")
        self.bar.grid(row=0, column=0, sticky="ew")
        self.clock = ttk.Label(self.activity, style="Quiet.TLabel", width=12, anchor="e")
        self.clock.grid(row=0, column=1, padx=(10, 0))
        self.cancel_button = ttk.Button(self.activity, text=self.t("Cancel"), command=self.cancel)
        self.cancel_button.grid(row=0, column=2, padx=(10, 0))

        self.after_done = ttk.Frame(frame)
        self.after_done.grid(row=6, column=0, columnspan=2, sticky="w", pady=(10, 0))
        ttk.Button(self.after_done, text=self.t("Open file"), command=lambda: open_path(self.made)).grid(
            row=0, column=0)
        ttk.Button(self.after_done, text=self.t("Open folder"), command=lambda: open_path(self.made.parent)).grid(
            row=0, column=1, padx=(8, 0))
        if not self.made or self.busy:
            self.after_done.grid_remove()

        self.options = options = ttk.Frame(frame)
        options.grid(row=8, column=0, columnspan=2, sticky="ew")
        options.columnconfigure((0, 1), weight=1)
        self.corner = ttk.Button(frame, style="Corner.TButton", width=0, command=lambda: self.show("options"))
        self.corner.grid(row=9, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(frame, text="ⓘ", width=0, style="Corner.TButton", command=self.open_about).grid(
            row=9, column=0, sticky="w", pady=(10, 0))

        ttk.Label(options, text=self.t("Video language")).grid(row=0, column=0, columnspan=2, sticky="w", pady=(16, 4))
        row = ttk.Frame(options)
        row.grid(row=1, column=0, columnspan=2, sticky="w")
        automatic, *others = notes.LANGUAGES
        self.automatic = ttk.Button(row, text=self.t(automatic), command=lambda: self.language.set(automatic))
        self.automatic.pack(side="left", fill="y")
        self.others = dropdown(row, [self.label(name) for name in others],
                               lambda number: self.language.set(others[number]),
                               [number for number, name in enumerate(others) if notes.LANGUAGES[name] in UNRELIABLE])
        self.others.pack(side="left", fill="y", padx=(8, 0))
        key = ttk.Frame(options)
        key.grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Label(key, image=self.mark).pack(side="left", padx=(0, 6))
        ttk.Label(key, text=self.t("less reliable"), style="Quiet.TLabel").pack(side="left")
        under_translate = ttk.Frame(options)
        under_translate.grid(row=3, column=0, columnspan=2, sticky="w", pady=(10, 0))
        translating = ttk.Frame(under_translate)
        translating.pack(anchor="w")
        self.reasons = {"originals": why(translating, under_translate)}  # why a control is grayed
        ttk.Label(translating, text=self.t("Translate to")).pack(side="left", padx=(0, 8))
        targets = ["", *translate.TARGETS]
        self.targets = dropdown(translating, [self.target_label(code) for code in targets],
                                lambda number: self.translate_to.set(targets[number]))
        self.targets.pack(side="left")
        self.original_tick = ttk.Checkbutton(translating, text=self.t("Keep original"), variable=self.originals)
        self.original_tick.pack(side="left", padx=(12, 0))

        self.toggle = ttk.Button(options, command=lambda: self.show("history"))
        self.toggle.grid(row=4, column=0, sticky="w", pady=(16, 0))
        self.gear = ttk.Button(options, command=lambda: self.show("preferences"))
        self.gear.grid(row=4, column=1, sticky="e", pady=(16, 0))

        self.panel = ttk.Frame(options)
        self.panel.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        self.panel.columnconfigure(0, weight=1)
        self.list = tk.Listbox(self.panel, height=6, activestyle="none", background="white", foreground=INK,
                               relief="flat", highlightthickness=1, highlightbackground=EDGE, highlightcolor=INK,
                               selectbackground=SOFT, selectforeground=INK)
        self.list.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.list.bind("<Double-Button-1>", lambda event: self.open_past())
        self.list.bind("<Return>", lambda event: self.open_past())
        for button in ("<Button-3>", "<Button-2>") if sys.platform == "darwin" else ("<Button-3>",):
            self.list.bind(button, self.history_menu)
        ttk.Button(self.panel, text=self.t("Open file"), command=self.open_past).grid(
            row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Button(self.panel, text=self.t("Clear history"), command=self.clear).grid(
            row=1, column=1, sticky="e", pady=(8, 0))

        self.preferences = ttk.Frame(options)
        self.preferences.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        self.preferences.columnconfigure(0, weight=1)
        ttk.Separator(self.preferences).grid(row=0, column=0, sticky="ew", pady=(0, 8))  # sets the buttons apart
        everyday = ttk.Frame(self.preferences)  # what people change most, one line each
        everyday.grid(row=1, column=0, sticky="ew")
        everyday.columnconfigure(1, weight=1)

        def named(row, text):
            label = ttk.Label(everyday, text=text)
            label.grid(row=row, column=0, sticky="w", padx=(0, 16), pady=4)
            holder = ttk.Frame(everyday)
            holder.grid(row=row, column=1, sticky="ew", pady=4)
            return label, holder

        codes = list(ui_text.APP_LANGUAGES)

        def speak(number):
            self.app_language.set(codes[number])
            self.change_app_language()

        _, language = named(0, self.t("App language"))
        languages = dropdown(language, list(ui_text.APP_LANGUAGES.values()), speak)
        languages.set(ui_text.APP_LANGUAGES[self.app_language.get()])
        languages.pack(side="left")

        _, saving = named(1, self.t("Save as"))
        for key, (*_, short) in OUTPUTS.items():
            ttk.Checkbutton(saving, text=self.t(short), variable=self.saves[key],
                            command=lambda key=key: self.change_save_as(key)).pack(side="left", padx=(0, 12))

        _, holding = named(2, self.t("Include"))
        line = ttk.Frame(holding)
        line.pack(anchor="w")
        ticks = {}
        for key, label in INCLUDES.items():
            ticks[key] = ttk.Checkbutton(line, text=self.t(label), variable=self.includes[key],
                                         command=lambda key=key: self.change_include(key))
            ticks[key].pack(side="left", padx=(0, 12))
        self.screen_tick = ticks["screen"]
        self.reasons["screen"] = why(line, holding)

        naming, where = named(3, self.t("Save to"))  # the box shows the folder, the button changes it
        where.columnconfigure(0, weight=1)
        self.where = ttk.Entry(where, width=1)
        self.where.grid(row=0, column=0, sticky="nsew")
        ttk.Button(where, text=self.t("Change…"), width=0, command=self.pick_folder).grid(
            row=0, column=1, padx=(8, 0))
        ttk.Button(where, text="✕", width=0, command=self.reset_folder).grid(row=0, column=2, padx=(4, 0))
        self.show_folder()

        self.notes = {}
        _, keeping_models = named(4, self.t("Models"))  # download them, or open the folder they are in
        self.get_models = ttk.Button(keeping_models, command=self.models_button)
        self.get_models.pack(side="left")
        ttk.Button(keeping_models, text="ⓘ", width=0, style="Info.TButton", command=lambda: self.show("models")).pack(
            side="left", anchor="n")
        self.notes["models"] = about_models = ttk.Frame(everyday)
        about_models.grid(row=5, column=0, columnspan=2, sticky="w")
        ttk.Label(about_models, style="Quiet.TLabel", wraplength=width, text=self.t(
            "Speech, screen and translation models: 1.1 GB from Hugging Face and argos-net.com.")).pack(anchor="w")
        ttk.Button(about_models, text=self.t("Where they come from"), command=lambda: webbrowser.open(
            home.PAGE + "/blob/main/TECHNICAL.md#models-and-credits")).pack(anchor="w", pady=(4, 0))

        self.more = ttk.Button(self.preferences, style="Section.TButton", command=lambda: self.show("advanced"))
        self.more.grid(row=2, column=0, sticky="w", pady=(8, 0))
        inside = width - round(16 * self.scale)
        self.advanced = advanced = ttk.Frame(self.preferences, padding=(round(16 * self.scale), 4, 0, 4))
        advanced.grid(row=3, column=0, sticky="ew")

        def explained(row, key, label, variable, explanation, **more):
            """A tick box with a small mark beside it that shows what it does."""
            line = ttk.Frame(advanced)
            line.grid(row=row, column=0, sticky="w", pady=2)
            box = ttk.Checkbutton(line, text=label, variable=variable, **more)
            box.pack(side="left")
            ttk.Button(line, text="ⓘ", width=0, style="Info.TButton", command=lambda: self.show(key)).pack(
                side="left", anchor="n")
            self.notes[key] = ttk.Label(advanced, text=explanation, style="Quiet.TLabel", wraplength=inside)
            self.notes[key].grid(row=row + 1, column=0, sticky="w")
            return box

        self.bigger = explained(0, "about", self.t("Bigger speech model"), self.better,
                                self.t("More accurate, about 3 times slower. 1.5 GB."), command=self.change_better)
        if sys.platform == "win32":
            nvidia, speech, screen = notes.card()
            switch = explained(2, "card", self.t("Use graphics card"), self.gpu,
                               self.t(card_notice(nvidia, speech, screen, home.FROZEN)))
            if not (speech or screen):
                switch.state(["disabled"])
        keeping = ttk.Checkbutton(advanced, text=self.t("Keep videos"), variable=self.keep)
        keeping.grid(row=4, column=0, sticky="w", pady=2)
        ttk.Checkbutton(advanced, text=self.t("Keep screenshots"), variable=self.pictures).grid(
            row=5, column=0, sticky="w", pady=2)
        self.link_settings = (keeping,)
        if localai:
            localai.rows(self, advanced, 6, dropdown, why)

        if not links:  # nothing to keep a history of, and no downloads to file
            for piece in self.link_settings:
                piece.grid_remove()
        for name, part in self.parts().items():
            if name not in self.open:
                part.grid_remove()
        self.show_language()
        self.show_output()
        self.show_target()
        self.fill()
        self.refresh()

    def parts(self):
        """The pieces that open and close."""
        return {"options": self.options, "history": self.panel, "preferences": self.preferences,
                "advanced": self.advanced, **self.notes}

    def show_language(self):
        name = self.language.get()
        automatic = name == next(iter(notes.LANGUAGES))
        self.automatic["style"] = "Chosen.TButton" if automatic else "TButton"
        self.others.set(self.t("Other language") if automatic else self.label(name))
        marked = notes.LANGUAGES[name] in UNRELIABLE
        self.others["style"] = ("TCombobox" if automatic else
                                "Marked.Chosen.TCombobox" if marked else "Chosen.TCombobox")

    def show_summary(self):
        """With the options shut, says which choices are not the usual ones, since they are remembered."""
        name, chosen = self.language.get(), []
        if name != next(iter(notes.LANGUAGES)):
            chosen.append(f"{self.t('Video language')}: {self.t(name)}")
        if self.translate_to.get():
            chosen.append(f"{self.t('Translate to')}: {self.target_label(self.translate_to.get())}")
        if len(self.included()) == 1:
            chosen.append(f"{self.t('Include')}: {self.t(INCLUDES[self.included()[0]])}")
        self.summary["text"] = " · ".join(chosen)
        if chosen and "options" not in self.open:
            self.summary.pack(anchor="w", pady=(8, 0))
        else:
            self.summary.pack_forget()

    def remember_choices(self):
        self.settings.update(video_language=self.language.get(), translate_to=self.translate_to.get() or None,
                             output=self.output.get(), save_as=self.offered(), include=self.included(),
                             keep_videos=self.keep.get(),
                             keep_pictures=self.pictures.get(), use_gpu=self.gpu.get(),
                             keep_original=self.originals.get())
        self.settings.pop("indonesian", None)
        write_settings(self.folder, self.settings)
        self.show_language()
        self.show_output()
        self.show_target()
        self.show_summary()
        self.gray()

    def offered(self):
        """What the list beside the button holds: the formats ticked under Save as."""
        return [key for key, ticked in self.saves.items() if ticked.get()]

    def change_save_as(self, key):
        if not self.offered():
            self.saves[key].set(True)  # there has to be something to make
        if self.output.get() not in self.offered():
            self.output.set(self.offered()[0])  # this also saves the ticks
        else:
            self.remember_choices()

    def included(self):
        return [key for key, ticked in self.includes.items() if ticked.get()]

    def change_include(self, key):
        if not self.included():
            self.includes[key].set(True)  # a file has to hold something
        self.remember_choices()

    def show_output(self):
        _, doing, _ = OUTPUTS[self.output.get()]
        self.make["text"] = self.t(doing)
        self.formats["values"] = [self.t(OUTPUTS[key][0]) for key in self.offered()]
        self.formats.set("")

    def widen_formats(self):
        """Just before the list opens: marks the current choice and stretches the list under the button."""
        self.formats.set(self.t(OUTPUTS[self.output.get()][0]))
        self.root.after_idle(self.formats.set, "")  # once the list has read it
        wider = self.make.winfo_width()
        ttk.Style(self.root).configure("Split.TCombobox", postoffset=(-wider, 0, wider, 0))

    def target_label(self, code):
        name = next((name for name, spoken in notes.LANGUAGES.items() if translate.CODES.get(spoken) == code), None)
        return self.t(name) if name else self.t("None")

    def show_target(self):
        self.targets.set(self.target_label(self.translate_to.get()))

    def notes_folder(self):
        """Where videos from links and their notes go. History and settings stay in the app's own folder."""
        return Path(self.settings["notes_folder"] or self.folder)

    def show_folder(self):
        self.where.state(["!readonly"])
        self.where.delete(0, "end")
        self.where.insert(0, self.settings["notes_folder"] or self.t("Beside the file"))
        self.where.state(["readonly"])
        self.where.after_idle(self.where.xview_moveto, 1)  # a long path shows its end

    def reset_folder(self):
        self.settings["notes_folder"] = None
        write_settings(self.folder, self.settings)
        self.show_folder()

    def pick_folder(self):
        chosen = filedialog.askdirectory(title=self.t("Save to"), initialdir=self.notes_folder(),
                                         parent=self.root)
        if chosen:
            self.settings["notes_folder"] = str(Path(chosen))
            write_settings(self.folder, self.settings)
            self.show_folder()

    def label(self, language):
        """A video language as the list shows it, with a square after one that did badly in testing."""
        return self.t(language) + (" ■" if notes.LANGUAGES[language] in UNRELIABLE else "")

    def tell(self, message, bad=False):
        """message is a function, so the same news can be worded again in another language."""
        self.message, self.bad = message, bad
        self.status.configure(text=message(), foreground=BAD if bad else INK)

    def draw_bar(self):
        """Filled as far as the step has got. A step that cannot tell gets the moving block."""
        if self.share is None:
            self.bar.configure(mode="indeterminate")
            self.bar.start(12)
        else:
            self.bar.stop()
            self.bar.configure(mode="determinate", value=100 * self.share)

    def show_activity(self):
        if not (self.busy or self.downloading):
            self.began = self.share = None
            self.bar.stop()
            self.activity.grid_remove()
            return
        self.activity.grid()
        self.draw_bar()
        if self.began is None:
            self.began = time.monotonic()
            self.tick(self.began)

    def tick(self, began):
        """Counts the time taken, so a long step is not mistaken for a stuck one."""
        if began != self.began:
            return
        minutes, seconds = divmod(int(time.monotonic() - began), 60)
        done = "" if self.share is None else f"{int(100 * self.share)}% · "
        self.clock["text"] = f"{done}{minutes}:{seconds:02}"
        self.root.after(500, self.tick, began)

    def gray(self):
        """Grays what cannot do anything just now, with the reason beside it."""
        blocked = unavailable(self.translate_to.get(), self.videos)
        for key, tick in (("originals", self.original_tick), ("screen", self.screen_tick)):
            tick.state(["disabled" if key in blocked else "!disabled"])
            self.reasons[key](self.t(blocked[key]) if key in blocked else None)
        if localai:
            localai.gray(self)

    def refresh(self):
        self.gray()
        ready = not self.busy and bool(self.link.get().strip() or self.videos)
        self.make["state"] = "normal" if ready else "disabled"
        self.choose["state"] = "disabled" if self.busy else "normal"
        self.formats.state(["disabled" if self.busy else "!disabled"])
        self.bigger["state"] = "disabled" if self.busy or self.downloading else "normal"
        self.cancel_button["state"] = "disabled" if self.busy and self.stop.is_set() else "normal"
        if self.videos:
            self.named["text"] = (self.videos[0].name if len(self.videos) == 1 else
                                  self.t("{} files chosen", len(self.videos)))
            self.picked.pack(fill="x", pady=(8, 0))
        else:
            self.picked.pack_forget()
        self.show_activity()
        missing = self.models_missing()
        self.get_models["text"] = self.t("Download (1.1 GB)") if missing else self.t("Open folder")
        self.get_models["state"] = "disabled" if missing and self.downloading else "normal"

    def fill(self):
        self.past = history.history(self.folder)
        self.list.delete(0, "end")
        for entry in self.past:
            what = entry["link"]
            what = what.split("://")[1] if "://" in what else Path(what).name
            self.list.insert("end", f"{entry.get('when', '')}   {what}")
        arrow = {name: "▾" if name in self.open else "▸" for name in ("history", "preferences")}
        self.toggle["text"] = f"{arrow['history']} {self.t('History ({})', len(self.past))}"
        self.gear["text"] = f"{arrow['preferences']} {self.t('Preferences')}"
        self.corner["text"] = "▲" if "options" in self.open else "▼"
        self.more["text"] = f"{'▾' if 'advanced' in self.open else '▸'} {self.t('Advanced')}"
        self.show_summary()

    def show(self, name):
        self.open ^= {name}
        other = {"history": "preferences", "preferences": "history"}.get(name)
        if name in self.open:
            self.open.discard(other)  # one long list at a time, so the window stays on the screen
        for part_name, part in self.parts().items():
            if part_name in self.open:
                part.grid()
            else:
                part.grid_remove()
        self.fill()

    def change_app_language(self):
        self.settings["app_language"] = self.app_language.get()
        write_settings(self.folder, self.settings)
        # Not while the list that the redraw is about to remove is still open.
        self.root.after_idle(self.draw)

    def change_better(self):
        wanted = self.better.get()
        if wanted and not notes.have_better():
            self.better.set(False)  # stays off until the files are here
            question = self.t("This downloads 1.5 GB from Hugging Face (Systran/faster-whisper-medium). "
                              "Download it now?")
            if messagebox.askyesno(self.t("Download the bigger speech model?"), question, parent=self.root):
                self.better.set(True)  # ticked while it downloads; saved only once the files have passed their check
                self.fetch("better-speech")
            return
        self.settings["better_speech"] = wanted
        write_settings(self.folder, self.settings)

    def models_missing(self):
        """Only the built program can be without models: from source, setup fetches them."""
        if not home.FROZEN:
            return False
        import get_model
        return not get_model.ready()

    def open_about(self):
        if self.about_window and self.about_window.winfo_exists():
            self.about_window.lift()
            self.about_window.focus_set()
            return
        self.about_window = window = tk.Toplevel(self.root, background="white")
        window.title(self.t("About"))
        window.resizable(False, False)
        window.transient(self.root)
        window.bind("<Escape>", lambda event: window.destroy())
        body = ttk.Frame(window, padding=20)
        body.grid()
        picture = tk.PhotoImage(master=window, file=ASSETS / "logo.png").subsample(4)
        logo = ttk.Label(body, image=picture)
        logo.picture = picture  # Tk drops a picture nothing else holds
        logo.grid(row=0, column=0, rowspan=3, padx=(0, 16))
        ttk.Label(body, text="Crumbnote", font=("TkDefaultFont", 14)).grid(row=0, column=1, sticky="w")
        ttk.Label(body, text=self.t("Version {}", home.VERSION), style="Quiet.TLabel").grid(row=1, column=1, sticky="w")
        ttk.Label(body, text=self.t("Turns video and audio into notes."), wraplength=round(260 * self.scale)).grid(
            row=2, column=1, sticky="w", pady=(8, 0))
        row = ttk.Frame(body)
        row.grid(row=3, column=0, columnspan=2, pady=(16, 0))
        for number, (label, target) in enumerate(about_links(home.HOME)):
            command = (lambda target=target: webbrowser.open(target) if isinstance(target, str) else open_path(target))
            ttk.Button(row, text=self.t(label), command=command).grid(  # three to a row keeps the window narrow
                row=number // 3, column=number % 3, sticky="ew", padx=4, pady=4)
        ttk.Label(body, text=self.t("Check notes and translations before you rely on them. Use only videos you have "
                                    "the right to use. No warranty."), style="Quiet.TLabel",
                  wraplength=round(320 * self.scale), justify="center", anchor="center").grid(
                      row=4, column=0, columnspan=2, pady=(12, 0))
        window.focus_set()

    def models_button(self):
        if self.models_missing():
            self.offer_models()
        else:
            open_path(notes.MODELS)

    def offer_models(self):
        """The built program arrives without models and asks before it fetches them."""
        import get_model
        if self.downloading or get_model.ready():
            return
        question = self.t("Crumbnote needs 1.1 GB of models from Hugging Face and argos-net.com. Download them now?")
        if messagebox.askyesno(self.t("Download the models?"), question, parent=self.root):
            self.fetch()

    def fetch(self, *names):
        """Runs the model downloader. No names means the models every job needs."""
        environment = {name: value for name, value in os.environ.items() if name != "HF_HUB_OFFLINE"}
        environment["HF_HUB_DISABLE_XET"] = "1"  # the plain way writes as it goes, which the bar can follow
        self.downloading = subprocess.Popen(model_command(*names), env=environment, stdout=subprocess.DEVNULL,
                                            stderr=subprocess.DEVNULL,
                                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                                            start_new_session=True)
        self.fetching_better = "better-speech" in names
        # A cancelled download keeps its finished files, so the bar counts what is there already.
        self.watched = notes.BETTER if self.fetching_better else notes.MODELS
        self.share = 0
        self.tell(lambda: self.t("Downloading the bigger speech model (1.5 GB). This can take a while…"
                                 if self.fetching_better else "Downloading the models (1.1 GB)…"))
        self.refresh()
        self.watch_download()

    def watch_download(self):
        if self.downloading is None:  # cancelled
            return
        code = self.downloading.poll()
        if code is None:
            expected = BETTER_BYTES if self.fetching_better else MODEL_BYTES
            self.share = max(self.share or 0, arrived(self.watched, expected))
            self.draw_bar()
            self.root.after(500, self.watch_download)
            return
        self.downloading, self.share = None, None
        if self.fetching_better:
            ready = code == 0 and notes.have_better()
            self.better.set(ready)
            self.settings["better_speech"] = ready
            write_settings(self.folder, self.settings)
            done = "The bigger speech model is ready."
        else:
            ready, done = code == 0, "Models ready."
        self.tell(lambda: self.t(done if ready else
                                 "The download did not finish. Check the internet connection and try again."),
                  bad=not ready)
        self.refresh()

    def cancel(self):
        if self.busy:
            self.stop.set()
            self.tell(lambda: self.t("Cancelling…"))
        elif self.downloading:
            self.end_download()
            self.better.set(False)
            self.tell(lambda: self.t("Cancelled."))
        self.refresh()

    def end_download(self):
        notes.end(self.downloading)  # the next try picks up the finished files
        self.downloading = None

    def close(self):
        if self.closing:
            return
        if (self.busy or self.downloading) and not messagebox.askyesno(
                self.t("Close Crumbnote?"), self.t("Crumbnote is still working. Stop and close?"), parent=self.root):
            return
        if self.downloading:
            self.end_download()
        if self.busy:  # finish() closes the window once the work has stopped
            self.closing = True
            self.cancel()
        else:
            self.root.destroy()

    def open_past(self):
        chosen = self.list.curselection()
        if not chosen:
            self.tell(lambda: self.t("Select a link in the history first."))
            return
        saved = Path(self.past[chosen[0]]["notes"])
        if saved.is_file() and saved.suffix[1:] in OUTPUTS:
            open_path(saved)
        else:
            self.tell(lambda: self.t("File moved or deleted."), bad=True)

    def history_menu(self, event):
        """Right-click on a line: its file, its folder, or the address it came from."""
        row = self.list.nearest(event.y)
        if row < 0:
            return
        self.list.selection_clear(0, "end")
        self.list.selection_set(row)
        entry = self.past[row]

        def folder():
            where = Path(entry["notes"]).parent
            if where.is_dir():
                open_path(where)
            else:
                self.tell(lambda: self.t("File moved or deleted."), bad=True)

        def copy():
            self.root.clipboard_clear()
            self.root.clipboard_append(entry["link"])

        menu = tk.Menu(self.list, tearoff=False)
        menu.add_command(label=self.t("Open file"), command=self.open_past)
        menu.add_command(label=self.t("Open folder"), command=folder)
        menu.add_command(label=self.t("Copy address"), command=copy)
        menu.tk_popup(event.x_root, event.y_root)

    def clear(self):
        history.forget(self.folder)
        self.fill()
        self.tell(lambda: self.t("History cleared. Your files stay."))

    def link_typed(self):
        if self.link.get().strip():
            self.videos = []  # the link is what Make notes will use now
        self.refresh()

    def deselect(self):
        self.videos = []
        self.link.set("")
        self.after_done.grid_remove()
        self.tell(lambda: self.t("Paste a link or choose a file.") if links else self.t("Choose a file."))
        self.refresh()

    def pick(self):
        kinds = " ".join("*" + kind for kind in notes.VIDEO_TYPES + notes.AUDIO_TYPES)
        chosen = filedialog.askopenfilenames(title=self.t("Choose file"), filetypes=[(self.t("Video and audio"), kinds)])
        if not chosen:
            return
        self.link.set("")
        self.videos = videos = [Path(path) for path in chosen]
        self.tell(lambda: "")
        self.after_done.grid_remove()
        self.refresh()

    def later(self, message, share=None):
        """Shows news from the working thread, unless Cancel has been pressed."""
        def show():
            if not self.stop.is_set():
                self.share = share
                self.tell(message)
                self.draw_bar()

        self.root.after(0, show)

    def start(self):
        link, videos = self.link.get().strip(), list(self.videos)
        if self.busy or not (link or videos):
            return
        if home.FROZEN:
            import get_model
            if not get_model.ready():
                if not self.downloading:
                    self.offer_models()
                return
        self.busy, self.made, self.stop = True, None, threading.Event()
        self.refresh()
        self.after_done.grid_remove()
        # While the bigger model is still downloading, its files are not all there and the small one is used.
        choices = (self.translate_to.get() or None, notes.LANGUAGES[self.language.get()],
                   self.better.get() and not self.downloading)
        extras = {"pictures": self.pictures.get(), "output": self.output.get(), "include": self.included(),
                  "gpu": self.gpu.get(), "originals": self.originals.get()}
        if localai:
            extras.update(localai.extras(self.folder, self.gpu.get()))
        threading.Thread(target=self.work, args=(link, videos, self.notes_folder(), self.keep.get(), extras,
                                                 self.stop, choices), daemon=True).start()

    def work(self, link, videos, folder, keep_video, extras, stop, choices):
        done, problems, cancelled, remarks = [], [], False, {}
        jobs = [link] if link else videos
        for number, job in enumerate(jobs, 1):
            name = None if link else job.name

            def progress(text, *values, number=number):
                self.later(lambda: (self.t("{} of {}: ", number, len(jobs)) if len(jobs) > 1 else "")
                           + self.t(text, *values) + "…", share_of(text, values))

            try:
                notes.check(stop)
                if link:
                    self.later(lambda: self.t("Downloading the video…"))
                    made = notes_from_link(job, folder, keep_video, stop, progress, *choices, **extras)
                    history.remember(self.folder, links.clean_link(link), made)
                else:
                    made = notes.make_notes(job, progress, *choices, stop=stop,
                                            into=self.settings["notes_folder"], **extras)
                    history.remember(self.folder, str(job), made)
                done.append(made)
            except notes.Cancelled:
                cancelled = True
                break
            except notes.Problem as problem:
                problems.append((name, problem.text, problem.values))
            except Exception as error:  # a damaged file must not leave the window stuck
                problems.append((name, None, (type(error).__name__,)))
            remarks[getattr(extras.get("local"), "remark", "")] = True  # in order, each said once
        remark = " ".join(filter(None, remarks))
        self.root.after(0, lambda: self.finish(done, problems, cancelled, remark))

    def finish(self, done, problems, cancelled=False, remark=""):
        self.busy = False
        if self.closing:
            self.root.destroy()
            return
        if done:
            self.made = done[-1]
            self.after_done.grid()

        def report():
            lines = [self.t("Saved {}", path.name) for path in done]
            for name, text, values in problems:
                name = name or self.t("Link")
                if text is None:
                    lines.append(self.t("{}: could not be read ({}).", name, *values))
                else:
                    lines.append(f"{name}: {self.t(text, *values)}")
            if cancelled:
                lines.append(self.t("Cancelled."))
            if remark:  # what a local model could not do; text and subtitle files have no room to say it
                lines.append(remark)
            return "\n".join(lines)

        self.tell(report, bad=bool(problems or remark))
        self.fill()
        self.refresh()


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # sharp text on a scaled Windows screen
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("B134x.Crumbnote")  # our icon on the taskbar
    except (AttributeError, OSError):
        pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
