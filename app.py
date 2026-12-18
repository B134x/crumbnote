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
ASSETS = Path(__file__).resolve().parent / "assets"
# What can be made: its line in the list by the button, what the button then says, and its tick under Save as.
OUTPUTS = {"md": ("Notes (.md)", "Make notes", "Notes"), "txt": ("Text (.txt)", "Make text", "Text"),
           "srt": ("Subtitles (.srt)", "Make subtitles", "Subtitles")}
# What the model downloads add up to, to say how far they have got.
MODEL_BYTES, BETTER_BYTES = 1_070_000_000, 1_620_000_000
# What a file can hold, ticked under Include.
INCLUDES = {"said": "Speech", "screen": "Screen"}
# How each speech language did in testing (docs/languages-review.md), shown in the list beside its name.
RATINGS = {"en": "Confident", "id": "Confident", "zh": "Fair", "ja": "Fair", "jw": "Unreliable"}
COLOURS = {"Confident": "#2e7d32", "Fair": "#e0a100", "Unreliable": "#c62828"}
MEANINGS = {"Confident": "Confident: few mistakes in testing", "Fair": "Fair: some mistakes, so check it",
            "Unreliable": "Unreliable: many mistakes. Choose Javanese yourself"}  # automatic does not find it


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
            "separate_files": saved.get("separate_files") is True,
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


def javanese_blocked(spoken, model, better):
    """Why a video in Javanese cannot be translated with what is chosen, or None."""
    if spoken != "jw":
        return None
    if not (model or "").lower().startswith("gemma-4"):
        return "Javanese cannot be translated yet"
    return None if better else "Tick Bigger speech model to translate Javanese"


def unavailable(translate_to, videos, javanese=None):
    """{control: reason} for what cannot do anything with the present choices; those are grayed."""
    blocked = {}
    if not translate_to:
        blocked["originals"] = "Choose Translate to first"
    if videos and all(video.suffix.lower() in notes.AUDIO_TYPES for video in videos):
        blocked["screen"] = "Audio has no screen"
    if javanese:
        blocked["translate"] = javanese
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
    for name, fill, edge, words in (("TCombobox", "white", EDGE, INK),):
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


def list_top(button_top, button_height, height, screen):
    """Where a list of this height starts: under its button, or above it when the screen ends first."""
    under = button_top + button_height
    return under if under + height <= screen else button_top - height


def dropdown(parent, labels, chosen):
    """A list to pick one from, which a second click closes. chosen(number) is told what was picked."""
    box = ttk.Combobox(parent, values=labels, state="readonly", width=18)

    def picked(event):
        box.selection_clear()
        chosen(box.current())

    box.bind("<<ComboboxSelected>>", picked)
    box.bind("<MouseWheel>", lambda event: "break")  # scrolling over it must not change the choice
    return box


def edit_menu(entry, t):
    """What a right-click on a text box offers. A box that cannot be typed in can only be copied from."""
    menu = tk.Menu(entry, tearoff=False)
    locked = entry.instate(["readonly"]) or entry.instate(["disabled"])
    for label, event, changes in (("Copy", "<<Copy>>", False), ("Paste", "<<Paste>>", True)):
        menu.add_command(label=t(label), command=lambda event=event: entry.event_generate(event),
                         state="disabled" if changes and locked else "normal")
    return menu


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

        def offer(event):
            if not event.widget.instate(["readonly"]):
                event.widget.focus_set()  # so Paste goes where the click was
            edit_menu(event.widget, self.t).tk_popup(event.x_root, event.y_root)

        for button in ("<Button-3>", *(["<Button-2>"] if root.tk.call("tk", "windowingsystem") == "aqua" else [])):
            root.bind_class("TEntry", button, offer)
        size = round(10 * self.scale)
        self.squares = {rating: tk.PhotoImage(master=root, width=size, height=size) for rating in COLOURS}
        for rating, square in self.squares.items():
            square.put(COLOURS[rating], to=(0, 0, size, size))
        self.link = tk.StringVar(root)
        self.language = tk.StringVar(root, self.settings["video_language"])
        self.translate_to = tk.StringVar(root, self.settings["translate_to"] or "")
        self.output = tk.StringVar(root, self.settings["output"])
        self.saves = {key: tk.BooleanVar(root, key in self.settings["save_as"]) for key in OUTPUTS}
        self.includes = {key: tk.BooleanVar(root, key in self.settings["include"]) for key in INCLUDES}
        self.keep = tk.BooleanVar(root, self.settings["keep_videos"])
        self.pictures = tk.BooleanVar(root, self.settings["keep_pictures"])
        self.split = tk.BooleanVar(root, self.settings["separate_files"])
        self.gpu = tk.BooleanVar(root, self.settings["use_gpu"])
        self.originals = tk.BooleanVar(root, self.settings["keep_original"])
        self.stop, self.closing = threading.Event(), False
        self.app_language = tk.StringVar(root, self.settings["app_language"])
        self.better = tk.BooleanVar(root, self.settings["better_speech"] and notes.have_better())
        self.message = lambda: self.t("Paste a link or choose a file.") if links else self.t("Choose a file.")
        self.frame = self.began = self.share = self.about_window = self.listing = self.why_untranslated = None
        self.bad = False
        self.draw()
        self.link.trace_add("write", lambda *changes: self.link_typed())
        for choice in (self.language, self.translate_to, self.output, self.keep, self.pictures, self.gpu, self.originals,
                       self.split):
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
        self.close_languages()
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
        self.clock = ttk.Label(self.activity, style="Quiet.TLabel", width=12, anchor="center")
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
        self.others = ttk.Menubutton(row, width=16, compound="right")  # opens the list with the colour boxes
        for event in ("<Button-1>", "<space>", "<Return>"):
            self.others.bind(event, lambda event: self.open_languages())
        self.others.pack(side="left", fill="y", padx=(8, 0))
        ttk.Button(row, text="ⓘ", width=0, style="Info.TButton", command=lambda: self.show("colours")).pack(
            side="left", anchor="n")
        meanings = ttk.Frame(options)
        meanings.grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))
        for rating, meaning in MEANINGS.items():
            ttk.Label(meanings, image=self.squares[rating], compound="left", style="Quiet.TLabel",
                      text="  " + self.t(meaning)).pack(anchor="w")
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
        self.save_ticks = {key: ttk.Checkbutton(saving, text=self.t(short), variable=self.saves[key],
                                                command=lambda key=key: self.change_save_as(key))
                           for key, (*_, short) in OUTPUTS.items()}

        label, holding = named(2, self.t("Include"))
        label.grid_configure(sticky="nw")  # level with its boxes, not between them and the tick below
        row = ttk.Frame(holding)
        row.pack(anchor="w")
        line = ttk.Frame(row)
        line.pack(side="left")
        self.include_ticks = {key: ttk.Checkbutton(line, text=self.t(label), variable=self.includes[key],
                                                   command=lambda key=key: self.change_include(key))
                              for key, label in INCLUDES.items()}
        self.screen_tick = self.include_ticks["screen"]
        self.reasons["screen"] = why(row, holding)

        # Save as and Include share their columns, so the boxes stand under one another.
        gap = round(8 * self.scale)
        for ticks, frame in ((self.save_ticks, saving), (self.include_ticks, line)):
            for number, tick in enumerate(ticks.values()):
                tick.grid(row=0, column=number, sticky="w")
        self.root.update_idletasks()  # their widths are known only once laid out
        for number, pair in enumerate(zip(self.save_ticks.values(), self.include_ticks.values())):
            widest = max(tick.winfo_reqwidth() for tick in pair) + gap
            saving.columnconfigure(number, minsize=widest)
            line.columnconfigure(number, minsize=widest)
        for tick in list(self.save_ticks.values())[len(self.include_ticks):]:
            tick.grid_configure(padx=(0, gap))

        parting = ttk.Frame(holding)
        parting.pack(anchor="w", pady=(4, 0))
        self.split_tick = ttk.Checkbutton(parting, text=self.t("A file for each part"), variable=self.split)
        self.split_tick.pack(side="left")
        ttk.Button(parting, text="ⓘ", width=0, style="Info.TButton", command=lambda: self.show("split")).pack(
            side="left", anchor="n")
        told = ttk.Frame(holding)  # its note is shown with grid, which this frame's packed rows cannot take
        told.pack(anchor="w")
        ttk.Frame(told, height=1).grid(row=0, column=0)  # keeps no room once the note is shut
        about_split = ttk.Label(told, style="Quiet.TLabel", wraplength=round(280 * self.scale), text=self.t(
            "Writes what is said, what is on screen and any summary each into a file of its own. Subtitles stay one "
            "file."))
        about_split.grid(row=1, column=0, sticky="w")

        naming, where = named(3, self.t("Save to"))  # the box shows the folder, the button changes it
        where.columnconfigure(0, weight=1)
        self.where = ttk.Entry(where, width=1)
        self.where.grid(row=0, column=0, sticky="nsew")
        ttk.Button(where, text=self.t("Change…"), width=0, command=self.pick_folder).grid(
            row=0, column=1, padx=(8, 0))
        ttk.Button(where, text="✕", width=0, command=self.reset_folder).grid(row=0, column=2, padx=(4, 0))
        self.show_folder()

        self.notes = {"colours": meanings, "split": about_split}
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
                                self.t("More accurate, up to 2 times slower. 1.6 GB."), command=self.change_better)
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

    def open_languages(self):
        """The languages under their button, each with the colour of how it did in testing at the right edge."""
        self.close_languages()
        self.listing = window = tk.Toplevel(self.root, background=EDGE)  # shows as a thin border
        window.overrideredirect(True)
        box = tk.Frame(window, background="white")
        box.pack(padx=1, pady=1)
        tk.Frame(box, width=self.others.winfo_width() - 2, height=0).pack()  # at least as wide as the button
        self.listed, margin = {}, round(10 * self.scale)  # the same left of the words and right of the boxes
        for name in list(notes.LANGUAGES)[1:]:
            self.listed[name] = line = tk.Frame(box, background="white")
            line.pack(fill="x")
            word = tk.Label(line, text=self.t(name), background="white", foreground=INK, borderwidth=0,
                            padx=margin, pady=round(6 * self.scale))
            word.pack(side="left")
            square = tk.Label(line, image=self.squares[RATINGS[notes.LANGUAGES[name]]], background="white",
                              borderwidth=0)
            square.pack(side="right", fill="y", padx=(0, margin))  # a label's own padx does nothing to a picture
            for piece in (line, word, square):
                piece.bind("<Enter>", lambda event, name=name: self.point_at(name))
                piece.bind("<ButtonRelease-1>", lambda event, name=name: self.pick_language(name))
        self.point_at(self.language.get() if self.language.get() in self.listed else next(iter(self.listed)))

        def outside(event):  # the window holds all clicks while it is open
            if not (0 <= event.x_root - window.winfo_rootx() < window.winfo_width()
                    and 0 <= event.y_root - window.winfo_rooty() < window.winfo_height()):
                self.close_languages()
                return "break"

        def step(by):
            names = list(self.listed)
            self.point_at(names[(names.index(self.pointed) + by) % len(names)])

        window.bind("<Button-1>", outside)
        window.bind("<Up>", lambda event: step(-1))
        window.bind("<Down>", lambda event: step(1))
        for key in ("<Return>", "<space>"):
            window.bind(key, lambda event: self.pick_language(self.pointed, keys=True))
        window.bind("<Escape>", lambda event: self.close_languages(keys=True))
        window.bind("<FocusOut>", lambda event: self.close_languages())
        window.update_idletasks()  # its height is known only once laid out
        top = list_top(self.others.winfo_rooty(), self.others.winfo_height(), window.winfo_reqheight(),
                       window.winfo_screenheight())
        window.geometry(f"+{self.others.winfo_rootx()}+{top}")
        window.update_idletasks()
        window.focus_force()
        with contextlib.suppress(tk.TclError):  # not yet on screen
            window.grab_set()
        return "break"

    def point_at(self, name):
        self.pointed = name
        for other, line in self.listed.items():
            for piece in (line, *line.winfo_children()):
                piece["background"] = SOFT if other == name else "white"

    def pick_language(self, name, keys=False):
        self.close_languages(keys)
        self.language.set(name)

    def close_languages(self, keys=False):
        """keys: it was worked from the keyboard, so the button takes the focus back and shows it."""
        window, self.listing = self.listing, None
        if window and window.winfo_exists():
            window.destroy()
            (self.others if keys else self.root).focus_set()

    def show_language(self):
        name = self.language.get()
        automatic = name == next(iter(notes.LANGUAGES))
        self.automatic["style"] = "Chosen.TButton" if automatic else "TButton"
        self.others["text"] = self.t("Other language") if automatic else self.t(name) + "  "
        self.others["image"] = "" if automatic else self.squares[RATINGS[notes.LANGUAGES[name]]]
        self.others["style"] = "TMenubutton" if automatic else "Chosen.TMenubutton"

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
                             keep_pictures=self.pictures.get(), use_gpu=self.gpu.get(), separate_files=self.split.get(),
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

    def javanese_blocked(self):
        model = localai.read(self.folder)["model"] if localai else None
        return javanese_blocked(notes.LANGUAGES[self.language.get()], model, self.better.get())

    def gray(self):
        """Grays what cannot do anything just now, with the reason beside it."""
        blocked = unavailable(self.translate_to.get(), self.videos, self.javanese_blocked())
        self.targets.state(["disabled" if "translate" in blocked else "!disabled"])
        for key, tick in (("originals", self.original_tick), ("screen", self.screen_tick)):
            reason = blocked.get("translate") if key == "originals" else None
            reason = reason or blocked.get(key)
            tick.state(["disabled" if reason else "!disabled"])
            self.reasons[key](self.t(reason) if reason else None)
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
            question = self.t("This downloads 1.6 GB from Hugging Face (mobiuslabsgmbh/faster-whisper-large-v3-turbo). "
                              "Download it now?")
            if messagebox.askyesno(self.t("Download the bigger speech model?"), question, parent=self.root):
                self.better.set(True)  # ticked while it downloads; saved only once the files have passed their check
                self.fetch("better-speech")
            return
        self.settings["better_speech"] = wanted
        write_settings(self.folder, self.settings)
        self.gray()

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
        self.tell(lambda: self.t("Downloading the bigger speech model (1.6 GB). This can take a while…"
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
        if links and "://" in entry["link"]:  # only a copy with a link box, and only for a line that was a link
            menu.add_command(label=self.t("Use link"), command=lambda: self.link.set(entry["link"]))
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
        kinds = " ".join("*" + kind for kind in notes.VIDEO_TYPES + notes.AUDIO_TYPES + notes.PICTURE_TYPES)
        chosen = filedialog.askopenfilenames(title=self.t("Choose file"), filetypes=[(self.t("Video, audio and pictures"), kinds)])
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
        self.why_untranslated = self.translate_to.get() and self.javanese_blocked()  # said when the job ends
        target = None if self.why_untranslated else self.translate_to.get() or None
        choices = (target, notes.LANGUAGES[self.language.get()],
                   self.better.get() and not self.downloading)
        extras = {"pictures": self.pictures.get(), "output": self.output.get(), "include": self.included(),
                  "gpu": self.gpu.get(), "originals": self.originals.get(), "split": self.split.get()}
        if localai:
            extras.update(localai.extras(self.folder, self.gpu.get()))
        threading.Thread(target=self.work, args=(link, videos, self.notes_folder(), self.keep.get(), extras,
                                                 self.stop, choices), daemon=True).start()

    def work(self, link, videos, folder, keep_video, extras, stop, choices):
        done, problems, cancelled, remarks, tips = [], [], False, {}, {}
        if self.why_untranslated:  # the list is grayed, and may be out of sight
            tips[self.why_untranslated] = True
        more = {**extras, "warn": lambda text: tips.setdefault(text, True)}
        jobs = [link] if link else videos
        for number, job in enumerate(jobs, 1):
            name = None if link else job.name

            def progress(text, *values, number=number):
                self.later(lambda: (self.t("{} of {}: ", number, len(jobs)) if len(jobs) > 1 else "")
                           + self.t(text, *values) + "…", share_of(text, values))

            try:
                notes.check(stop)
                if link:
                    if not links.copy_of(link, folder):  # a copy from an earlier run is used as it is
                        self.later(lambda: self.t("Downloading the video…"))
                    made = notes_from_link(job, folder, keep_video, stop, progress, *choices, **more)
                    history.remember(self.folder, links.clean_link(link), made)
                else:
                    made = notes.make_notes(job, progress, *choices, stop=stop,
                                            into=self.settings["notes_folder"], **more)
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
        self.root.after(0, lambda: self.finish(done, problems, cancelled, remark, list(tips)))

    def finish(self, done, problems, cancelled=False, remark="", tips=()):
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
            lines += [self.t(tip) for tip in tips]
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
