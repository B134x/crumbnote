"""Translates on this computer.

English to Indonesian uses the OPUS-MT model (CC-BY 4.0) as packaged by Argos.
Everything else uses M2M100 418M (Meta, MIT).
"""
import html
import re
from home import MODELS

MODEL = MODELS / "en-id"
MANY = MODELS / "m2m100"
ESCAPES = {"&": "&amp;", "|": "&#124;", "<": "&lt;", ">": "&gt;", "'": "&apos;", '"': "&quot;", "[": "&#91;", "]": "&#93;"}
END = "</w>"
KANA = re.compile(r"[\u3040-\u30ff\uff66-\uff9f]")
HAN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
# The speech languages whose videos are translated, as the speech model names them. None is a silent video.
SPOKEN = (None, "en", "id", "zh", "ja", "jw")
CODES = {"en": "en", "id": "id", "zh": "zh", "ja": "ja", "jw": "jv"}  # the speech model's name for each, to M2M100's
# What can be translated into. Javanese is left out: in testing the model wrote nonsense in it.
TARGETS = {"en": "English", "id": "Bahasa Indonesia", "zh": "Chinese", "ja": "Japanese"}


def read_codes(text):
    """The merges the model learned, ranked in the order they were listed."""
    pairs = [line.split() for line in text.splitlines() if line and not line.startswith("#version")]
    return {tuple(pair): rank for rank, pair in enumerate(pairs) if len(pair) == 2}


def split_word(word, ranks):
    pieces = [*word[:-1], word[-1] + END]
    while len(pieces) > 1:
        rank, at = min((ranks.get(pair, len(ranks)), i) for i, pair in enumerate(zip(pieces, pieces[1:])))
        if rank == len(ranks):
            break
        pieces[at:at + 2] = [pieces[at] + pieces[at + 1]]
    return [piece + "@@" for piece in pieces[:-1]] + [pieces[-1].removesuffix(END)]


def words_of(sentence):
    """Words and punctuation as the model was trained on them, so don't is Don + &apos;t."""
    marked = re.sub(r"(?<=\w)-(?=\w)", " \x00 ", sentence)
    found = re.findall(r"\x00|\d+(?:[.,]\d+)*|\w+|'\w+|[^\w\s]", marked)
    return ["@-@" if token == "\x00" else "".join(ESCAPES.get(c, c) for c in token) for token in found]


def join(tokens):
    text = html.unescape(" ".join(tokens)).replace(" @-@ ", "-")
    text = re.sub(r"\s+([.,!?;:%)\]])", r"\1", text)
    text = re.sub(r"(?<=\w) ' ?(s|m|re|ve|ll|d|t)\b", r"'\1", text)  # I 'm -> I'm
    return re.sub(r"([(\[])\s+", r"\1", text).strip()


# The emoji blocks, plus the older emojis that sit among ordinary symbols. Keys, notes, ticks and arrows stay.
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u200D\uFE0F\u20E3\u2600\u2601\u263A\u2705\u2728\u274C\u274E"
                   "\u2753-\u2755\u2757\u2764\u26A0\u26A1\u2B50\u2B55]")


def without_emoji(line):
    """The line as the model should read it. Emojis only confuse it. Nothing else changes."""
    if not EMOJI.search(line):
        return line
    text = re.sub(r"\s+", " ", EMOJI.sub(" ", line)).strip()
    return re.sub(r" ([.,!?;:])", r"\1", text)


def worth_it(line):
    """Code, addresses and lone words are better left as they are."""
    if KANA.search(line) or HAN.search(line):
        return len(KANA.findall(line)) + len(HAN.findall(line)) >= 2
    return not re.search(r"[/=_{}<>;]|\(\)", line) and len(re.findall(r"[A-Za-z]{2,}", line)) >= 2


# Words that are Indonesian and nothing else, so a caption holding one is not mistaken for English.
INDONESIAN = frozenset("""yang untuk dengan tidak akan pada juga sudah belum bisa anda kamu saya kami kita mereka adalah
jika kalau karena supaya oleh dalam lebih sangat hanya masih sedang telah harus dapat bagaimana kenapa siapa kapan
semua setiap sebelum sesudah setelah saat ketika lalu kemudian tetapi namun serta sebagai secara tanpa hingga sampai
tentang kepada terhadap antara seperti bahwa maka saja jangan silakan mohon tolong terima kasih selamat pagi siang
malam besok kemarin masuk keluar daftar simpan hapus kirim batal lanjut lanjutkan kembali pilih buka tutup
unduh unggah bagikan gratis bayar harga akun pengguna aplikasi pengaturan bantuan pesan berhasil gagal periksa
tampilkan ubah tambah kurang buat klik perubahan pembayaran""".split())
# Short ones that can be a name or part of one; it takes two of them.
ALSO_INDONESIAN = frozenset("dan di ke dari ini itu ada apa atau".split())


def indonesian(line):
    found = set(re.findall(r"[a-z]+", line.lower()))
    return bool(found & INDONESIAN) or len(found & ALSO_INDONESIAN) > 1 or \
        any(len(word) > 6 and word.endswith(("kan", "nya")) for word in found)


# More words that show a caption is Indonesian, too loose to decide anything else by.
CAPTION = frozenset("""cara sama bukan lagi buat nih udah gak nggak tapi aja bisa jadi biar belum mau perlu punya apakah
mengapa jawaban soal materi belajar baru baris kolom kali hasil jika maka sesuai""".split())


# Words plain English captions have and Indonesian and Javanese ones do not; it takes two of them.
ENGLISH = frozenset("""the you your and of to is are for with this that how what not can will our from they was were
have has been please""".split())


def looks_indonesian(line):
    found = set(re.findall(r"[a-z]+", line.lower()))
    return indonesian(line) or bool(found & (ALSO_INDONESIAN | CAPTION)) or \
        any(re.fullmatch(r"(ke|pe|ber)[a-z]{3,}an", word) for word in found)  # kebutuhan, penjelasan


def source_of(line, spoken):
    """The language a line of screen text is in. Chinese and Japanese show in the letters. Latin letters
    follow the speech in an Indonesian or Javanese video; otherwise they are English unless plainly Indonesian."""
    if KANA.search(line):
        return "ja"
    if HAN.search(line):
        return "ja" if spoken == "ja" else "zh"
    if indonesian(line):
        return "id"
    if len(set(re.findall(r"[a-z]+", line.lower())) & ENGLISH) > 1:
        return "en"
    return {"id": "id", "jw": "jv"}.get(spoken, "en")


def broken(text):
    """The marks a standard model leaves where it has no word. Such a line is not translated."""
    return "<unk>" in text or "⁇" in text


def repeats(line, other):
    """Whether a "translation" is the line over again, at most with a small word put in front."""
    bare = lambda text: re.sub(r"^(by|the|and) ", "", " ".join(re.findall(r"\w+", text.lower())))
    return bare(line) == bare(other)


def handed_back(line, other):
    """Whether half the words or more came back as they went in."""
    words, kept = re.findall(r"[a-z]+", line.lower()), set(re.findall(r"[a-z]+", other.lower()))
    return 0 < len(words) <= 2 * sum(word in kept for word in words)


def translate(speech, screen, spoken, target="id", folders=(MODEL, MANY), device="cpu"):
    """Returns {line: translation}. speech and screen are lists of lines; spoken is the speech's language.
    Lines already in the target language are left out."""
    # The model reads each line without its emojis, and the answer is filed under the line as it was written.
    origin = {}
    for line in [*speech, *screen]:
        if without_emoji(line):
            origin.setdefault(without_emoji(line), []).append(line)
    speech, screen = [without_emoji(line) for line in speech if without_emoji(line)], \
        [without_emoji(line) for line in screen if without_emoji(line)]
    wanted = {}
    said = CODES.get(spoken)
    for line in speech:
        if said and said != target:
            wanted[line] = said
    for line in screen:
        source = source_of(line, spoken)
        if source != target:
            wanted.setdefault(line, source)
    # Every spoken line with a letter in it is translated. Code and lone words on screen are left as they are.
    spoken_lines = set(speech)
    wanted = {line: source for line, source in wanted.items()
              if source != "jv"  # the standard models cannot read Javanese, so it stays as heard
              and (worth_it(line) or (line in spoken_lines and any(map(str.isalpha, line))))}
    done = {}
    english = [line for line, source in wanted.items() if source == "en" and target == "id"]
    others = {line: source for line, source in wanted.items() if line not in english}
    if english:
        done.update(Translator(folders[0], device)(english))
        # That model sometimes hands a line back as it was. The other one gets a try at those.
        plain = lambda text: re.sub(r"\W", "", text.lower())
        others.update({line: "en" for line in english
                       if plain(done.get(line, line)) == plain(line) or broken(done.get(line, ""))})
    if others:
        done.update(ManyTranslator(folders[1], device)(others, target))
    # An Indonesian video can show an English app. Into English, a caption that nothing marks as Indonesian and
    # that comes back half unchanged was English already.
    english_app = {line for line, source in wanted.items()
                   if target == "en" and source == "id" and line not in spoken_lines and not looks_indonesian(line)}
    # Nothing back, a broken answer or the line said again leaves the line as it was.
    kept = {line: other for line, other in done.items()
            if other and not broken(other) and not repeats(line, other)
            and not (line in english_app and handed_back(line, other))}
    return {written: other for line, other in kept.items() for written in origin.get(line, [line])}


class Translator:
    def __init__(self, folder=MODEL, device="cpu"):
        import ctranslate2
        self.ranks = read_codes((folder / "bpe.model").read_text(encoding="utf-8"))
        self.engine = ctranslate2.Translator(str(folder / "model"), device=device,
                                             compute_type="int8" if device == "cpu" else "int8_float16")

    def __call__(self, lines):
        """Returns {line: translation}."""
        wanted = list(dict.fromkeys(lines))
        if not wanted:
            return {}
        pieces = [[p for word in words_of(line) for p in split_word(word, self.ranks)] for line in wanted]
        results = self.engine.translate_batch(pieces, beam_size=4, max_decoding_length=256, max_batch_size=16)
        return {line: join(" ".join(r.hypotheses[0]).replace("@@ ", "").split()) for line, r in zip(wanted, results)}


class ManyTranslator:
    """M2M100: one model for many languages, told which one each line is in."""

    def __init__(self, folder=MANY, device="cpu"):
        import ctranslate2
        import sentencepiece
        self.pieces = sentencepiece.SentencePieceProcessor(model_file=str(folder / "sentencepiece.bpe.model"))
        self.engine = ctranslate2.Translator(str(folder), device=device,
                                             compute_type="int8" if device == "cpu" else "int8_float16")

    def __call__(self, lines, target="id"):
        """lines maps a line to its language code. Returns {line: translation}."""
        if not lines:
            return {}
        tokens = [[f"__{source}__", *self.pieces.encode(line, out_type=str), "</s>"] for line, source in lines.items()]
        # no_repeat_ngram_size stops the model saying the same words over and over on noisy input.
        results = self.engine.translate_batch(tokens, target_prefix=[[f"__{target}__"]] * len(tokens), beam_size=4,
                                              max_decoding_length=256, max_batch_size=16, no_repeat_ngram_size=4)
        return {line: self.pieces.decode(r.hypotheses[0][1:]).strip() for line, r in zip(lines, results)}
