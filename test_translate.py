"""What gets translated, and how words are split for the model. Run: python -m unittest"""
import unittest
from unittest import mock

import notes
import translate
from test_notes import screen


class Splitting(unittest.TestCase):
    def test_words_are_split_by_the_learned_merges_in_their_order(self):
        ranks = translate.read_codes("#version: 0.2\nl o\nlo w</w>\ne r</w>\n")
        self.assertEqual(translate.split_word("low", ranks), ["low"])
        self.assertEqual(translate.split_word("lower", ranks), ["lo@@", "w@@", "er"])

    def test_punctuation_stands_alone_and_comes_back_together(self):
        self.assertEqual(translate.words_of("Don't stop, now."), ["Don", "&apos;t", "stop", ",", "now", "."])
        self.assertEqual(translate.join(["Jangan", "berhenti", ",", "sekarang", "."]), "Jangan berhenti, sekarang.")

    def test_hyphens_go_in_and_come_out_the_way_the_model_writes_them(self):
        self.assertEqual(translate.words_of("vibe-coded"), ["vibe", "@-@", "coded"])
        self.assertEqual(translate.join(["router", "@-@", "mu", "."]), "router-mu.")

    def test_code_and_single_words_are_left_as_they_are(self):
        for line in ["GET /invoices/1042", "AND user_id = current_user", "Server", "200"]:
            with self.subTest(line=line):
                self.assertFalse(translate.worth_it(line))
        self.assertTrue(translate.worth_it("Check the owner on every endpoint"))

    def test_chinese_and_japanese_need_no_spaces_to_count(self):
        for line in ["请检查登录规则", "ログイン", "GET請求の規則"]:
            with self.subTest(line=line):
                self.assertTrue(translate.worth_it(line))
        self.assertFalse(translate.worth_it("第 3"))


class Apostrophes(unittest.TestCase):
    def test_a_contraction_comes_back_in_one_piece(self):
        self.assertEqual(translate.join(["I", "&apos;m", "asking", "why"]), "I'm asking why")
        self.assertEqual(translate.join(["I", "&apos;", "m", "here"]), "I'm here")
        self.assertEqual(translate.join(["don", "&apos;t"]), "don't")
        self.assertEqual(translate.join(["the", "&apos;", "rules", "&apos;"]), "the ' rules '")


class Spoken(unittest.TestCase):
    def test_short_and_unchanged_spoken_lines_still_get_translated(self):
        with mock.patch.object(translate, "Translator") as english, mock.patch.object(translate, "ManyTranslator") as many:
            english.return_value.return_value = {"Yeah": "Ya", "I know that": "I know that!"}
            many.return_value.return_value = {"I know that": "Aku tahu itu"}
            done = translate.translate(["Yeah", "I know that"], ["OK"], "en")
        self.assertEqual(done, {"Yeah": "Ya", "I know that": "Aku tahu itu"})
        english.return_value.assert_called_once_with(["Yeah", "I know that"])
        many.return_value.assert_called_once_with({"I know that": "en"}, "id")


class IndonesianOnScreen(unittest.TestCase):
    def test_indonesian_captions_in_an_english_video_are_left_as_they_are(self):
        captions = ["Silakan keluar dari aplikasi", "Klik untuk melanjutkan", "Simpan perubahan Anda",
                    "Lanjutkan pembayaran", "Buka pengaturan akun"]
        english = ["Save your changes", "Dan reads the data in Kenya", "Hari and Sandi explain"]
        with mock.patch.object(translate, "Translator") as into_indonesian, \
                mock.patch.object(translate, "ManyTranslator"):
            into_indonesian.return_value.return_value = {line: "x " + line for line in english}
            done = translate.translate([], captions + english, "en")
        into_indonesian.return_value.assert_called_once_with(english)
        self.assertEqual(sorted(done), sorted(english))

    def test_they_are_still_translated_into_english(self):
        with mock.patch.object(translate, "ManyTranslator") as many:
            many.return_value.return_value = {"Simpan perubahan Anda": "Save your changes"}
            done = translate.translate([], ["Simpan perubahan Anda"], "en", "en")
        many.return_value.assert_called_once_with({"Simpan perubahan Anda": "id"}, "en")
        self.assertEqual(done, {"Simpan perubahan Anda": "Save your changes"})


class Empty(unittest.TestCase):
    def test_a_line_the_model_returns_nothing_for_keeps_its_own_words(self):
        with mock.patch.object(translate, "ManyTranslator") as many:
            many.return_value.return_value = {"Halo semua": "", "Apa kabar": "How are you"}
            self.assertEqual(translate.translate(["Halo semua", "Apa kabar"], [], "id", "en"), {"Apa kabar": "How are you"})


class Unreadable(unittest.TestCase):
    def test_an_answer_with_an_unknown_word_mark_is_no_translation(self):
        with mock.patch.object(translate, "ManyTranslator") as many:
            many.return_value.return_value = {"Halo semua": "Hello <unk>", "Apa kabar": "How ⁇ you",
                                              "Selamat pagi": "Good morning"}
            done = translate.translate(["Halo semua", "Apa kabar", "Selamat pagi"], [], "id", "en")
        self.assertEqual(done, {"Selamat pagi": "Good morning"})

    def test_the_other_model_gets_a_try_at_a_line_that_came_back_broken(self):
        with mock.patch.object(translate, "Translator") as english, mock.patch.object(translate, "ManyTranslator") as many:
            english.return_value.return_value = {"Check the owner": "Periksa <unk>"}
            many.return_value.return_value = {"Check the owner": "Periksa pemiliknya"}
            self.assertEqual(translate.translate(["Check the owner"], [], "en"),
                             {"Check the owner": "Periksa pemiliknya"})


class Javanese(unittest.TestCase):
    def test_the_standard_translator_is_not_asked_to_read_it(self):
        with mock.patch.object(translate, "Translator") as english, mock.patch.object(translate, "ManyTranslator") as many:
            many.return_value.return_value = {"登录规则": "Login rules"}
            done = translate.translate(["sugeng rawuh kabeh"], ["登录规则", "Priksa aturan mlebu"], "jw", "en")
        many.return_value.assert_called_once_with({"登录规则": "zh"}, "en")
        english.assert_not_called()
        self.assertEqual(done, {"登录规则": "Login rules"})


class EnglishOnScreen(unittest.TestCase):
    def test_english_captions_in_an_indonesian_video_are_known_as_english(self):
        self.assertEqual(translate.source_of("Type your question and press send", "id"), "en")
        self.assertEqual(translate.source_of("Aturan masuk", "id"), "id")
        self.assertEqual(translate.source_of("Cara pakai the prompt ini", "id"), "id")
        self.assertEqual(translate.source_of("Upload the photo of your homework", "jw"), "en")

    def test_they_are_not_translated_into_english(self):
        with mock.patch.object(translate, "ManyTranslator") as many:
            many.return_value.return_value = {}
            translate.translate([], ["Type your question and press send"], "id", "en")
        many.assert_not_called()


class AppOnScreen(unittest.TestCase):
    def test_into_english_an_english_line_handed_back_is_left_alone_and_captions_are_kept(self):
        answers = {"Ask ChatGPT": "Ask the chat", "Study General Math": "General study of math",
                   "Coba sekarang": "Try now", "Diskon besar": "Big discount",
                   "Cara pakai ChatGPT Plus": "How to use ChatGPT Plus",
                   "output kebutuhan model": "output model needs"}
        with mock.patch.object(translate, "ManyTranslator") as many:
            many.return_value.return_value = answers
            done = translate.translate([], list(answers), "id", "en")
        self.assertEqual(sorted(done), ["Cara pakai ChatGPT Plus", "Coba sekarang", "Diskon besar",
                                        "output kebutuhan model"])


class Repeats(unittest.TestCase):
    def test_a_translation_that_only_repeats_the_line_is_left_out(self):
        with mock.patch.object(translate, "ManyTranslator") as many:
            many.return_value.return_value = {"Gauth Al Pro": "by Gauth Al Pro", "Dot products": "Dot Products",
                                              "Kartu belajar": "Study cards"}
            done = translate.translate([], ["Gauth Al Pro", "Dot products", "Kartu belajar"], "id", "en")
        self.assertEqual(done, {"Kartu belajar": "Study cards"})


class Sources(unittest.TestCase):
    def test_the_letters_show_chinese_and_japanese(self):
        self.assertEqual(translate.source_of("ログイン画面", "en"), "ja")
        self.assertEqual(translate.source_of("登录规则", "en"), "zh")
        self.assertEqual(translate.source_of("登録", "ja"), "ja")

    def test_latin_letters_follow_the_speech(self):
        self.assertEqual(translate.source_of("Priksa aturan mlebu", "jw"), "jv")
        self.assertEqual(translate.source_of("Login rules", "ja"), "en")
        self.assertEqual(translate.source_of("Login rules", None), "en")
        self.assertEqual(translate.source_of("Aturan masuk", "id"), "id")

    def test_each_line_goes_to_the_translator_for_its_language(self):
        english, many = mock.MagicMock(), mock.MagicMock()
        english.return_value.return_value = {"Login rules": "Aturan masuk"}
        many.return_value.return_value = {"こんにちは": "Halo"}
        with mock.patch.object(translate, "Translator", english), mock.patch.object(translate, "ManyTranslator", many):
            done = translate.translate(["こんにちは"], ["Login rules", "登録画面", "OK"], "ja")
        self.assertEqual(done, {"Login rules": "Aturan masuk", "こんにちは": "Halo"})
        english.return_value.assert_called_once_with(["Login rules"])  # "OK" on screen is left alone
        many.return_value.assert_called_once_with({"こんにちは": "ja", "登録画面": "ja"}, "id")

    def test_an_indonesian_video_keeps_its_own_words(self):
        with mock.patch.object(translate, "Translator") as english, mock.patch.object(translate, "ManyTranslator") as many:
            self.assertEqual(translate.translate(["Halo semua"], ["Aturan masuk"], "id"), {})
        english.assert_not_called()
        many.assert_not_called()


    def test_an_indonesian_video_can_be_put_into_english(self):
        with mock.patch.object(translate, "Translator") as english, mock.patch.object(translate, "ManyTranslator") as many:
            many.return_value.return_value = {"Halo semua": "Hello everyone"}
            done = translate.translate(["Halo semua"], [], "id", "en")
        self.assertEqual(done, {"Halo semua": "Hello everyone"})
        english.assert_not_called()  # that model only goes from English to Indonesian
        many.return_value.assert_called_once_with({"Halo semua": "id"}, "en")

    def test_words_already_in_the_wanted_language_are_left(self):
        with mock.patch.object(translate, "Translator") as english, mock.patch.object(translate, "ManyTranslator") as many:
            self.assertEqual(translate.translate(["Good morning all"], ["Login rules"], "en", "en"), {})
        english.assert_not_called()
        many.assert_not_called()


class Emojis(unittest.TestCase):
    def test_emojis_are_dropped_from_what_the_model_reads(self):
        for line, clean in [("I love this 😍 so much", "I love this so much"), ("Great job 👍🏽!", "Great job!"),
                            ("❤️ Thanks for watching", "Thanks for watching"), ("Family 👨‍👩‍👧 time", "Family time"),
                            ("✅ Done", "Done"), ("New ✨ look", "New look"), ("⭐ Rate us", "Rate us")]:
            with self.subTest(line=line):
                self.assertEqual(translate.without_emoji(line), clean)

    def test_marks_that_are_not_emojis_stay(self):
        for line in ["Price: $5 © 2026", "100% 完成", "Step 1 → Step 2", "Tom & Jerry™", "Press ⌘ K to search",
                     "♪ Happy birthday ♪", "✓ Done", "A ➜ B", "★ 4.5"]:
            with self.subTest(line=line):
                self.assertEqual(translate.without_emoji(line), line)

    def test_the_answer_is_filed_under_the_line_as_it_was_written(self):
        with mock.patch.object(translate, "Translator") as english, mock.patch.object(translate, "ManyTranslator"):
            english.return_value.return_value = {"I love this so much": "Aku suka ini"}
            done = translate.translate(["I love this 😍 so much"], [], "en")
        self.assertEqual(done, {"I love this 😍 so much": "Aku suka ini"})
        english.return_value.assert_called_once_with(["I love this so much"])

    def test_a_line_of_nothing_but_emojis_is_not_translated(self):
        with mock.patch.object(translate, "Translator") as english, mock.patch.object(translate, "ManyTranslator") as many:
            self.assertEqual(translate.translate(["🎉🎉🎉"], ["🔥", "👍 👍"], "en"), {})
        english.assert_not_called()
        many.assert_not_called()


class Notes(unittest.TestCase):
    def test_the_translation_sits_beside_the_original(self):
        page = notes.build("a", [(1.0, "Keep less data.")], [(screen(0, "Login rules", "Server"), "f/0.jpg")],
                           {"Keep less data.": "Simpan [sedikit] data.", "Login rules": "Aturan login"})
        self.assertIn("**0:01** Keep less data.", page)
        self.assertIn("*ID:* Simpan \\[sedikit\\] data.", page)
        self.assertIn("- Login rules → Aturan login", page)
        self.assertIn("- Server\n", page)
        self.assertIn("machine translation", page)



if __name__ == "__main__":
    unittest.main()
