# tests/test_arabic_normalizer.py
# Arabic literals use explicit \u escapes (brief note: avoids editor mangling of
# combining marks / visually ambiguous letters like ى vs ي).
import pytest

from app.indexing.arabic_normalizer import AR_DIACRITICS_PATTERN, full, light


class TestLight:
    def test_strips_harakat_and_shadda(self):
        # مُحَمَّد → محمد
        assert light("\u0645\u064F\u062D\u064E\u0645\u0651\u064E\u062F") == "\u0645\u062D\u0645\u062F"

    def test_strips_tatweel(self):
        # الإســلام → الاسلام (tatweel stripped; إ unified to ا per light spec)
        assert light("\u0627\u0644\u0625\u0633\u0640\u0640\u0644\u0627\u0645") == "\u0627\u0644\u0627\u0633\u0644\u0627\u0645"

    def test_strips_superscript_alef(self):
        # ٱللَّهُ → الله
        assert light("\u0671\u0644\u0644\u0651\u0647\u064F") == "\u0627\u0644\u0644\u0647"

    def test_unifies_alef_variants(self):
        # أإآٱ → اااا
        assert light("\u0623\u0625\u0622\u0671") == "\u0627\u0627\u0627\u0627"

    def test_unifies_teh_marbuta(self):
        assert light("صلاة") == "صلاه"

    def test_unifies_alef_maqsura_and_yeh(self):
        # عيسى دائئ → عيسي دايي (ى→ي and ئ→ي)
        assert light("\u0639\u064A\u0633\u0649 \u062F\u0627\u0626\u0626") == "\u0639\u064A\u0633\u064A \u062F\u0627\u064A\u064A"

    def test_unifies_waw_yeh_hamza_forms(self):
        # سُئِلَ سُؤَالا → سيل سوالا (asserts ؤ→و ئ→ي)
        assert light("\u0633\u064F\u0626\u0650\u0644\u064E \u0633\u064F\u0624\u064E\u0627\u0644\u0627") == "\u0633\u064A\u0644 \u0633\u0648\u0627\u0644\u0627"

    def test_nfkc_and_whitespace(self):
        # كِتَابٌ + NBSP + tatweels → "كتاب on" (NFKC folds NBSP; whitespace collapsed)
        assert light("\u0643\u0650\u062A\u0627\u0628\u064C\u00A0 \u0640\u0640on\u0640\u0640") == "\u0643\u062A\u0627\u0628 on"

    def test_idempotent(self):
        s = "\u0645\u064F\u062D\u064E\u0645\u0651\u064E\u062F\u064C \u0631\u064E\u0633\u064F\u0648\u0644\u064F \u0671\u0644\u0644\u0651\u0647\u0650"
        assert light(light(s)) == light(s)

    def test_plain_text_unchanged(self):
        assert light("محمد رسول الله") == "محمد رسول الله"

    def test_quranic_pause_marks_stripped(self):
        # إِنَّمَا ٱلصَّلَاةُ ۚ فَٱذۡكُرُوا۟ → انما الصلاه فاذكروا
        # (plain-alef spelling so U+0670 stripping doesn't delete the silent alef)
        assert light(
            "\u0625\u0650\u0646\u0651\u064E\u0645\u0627"
            " \u0671\u0644\u0635\u0651\u0644\u064E\u0627\u0629\u064F"
            " \u06DA"
            " \u0641\u064E\u0671\u0630\u06E1\u0643\u064F\u0631\u0648\u0627\u06DF"
        ) == "\u0627\u0646\u0645\u0627 \u0627\u0644\u0635\u0644\u0627\u0647 \u0641\u0627\u0630\u0643\u0631\u0648\u0627"

    def test_empty_and_whitespace_only(self):
        assert light("") == ""
        assert light("   ") == ""

    def test_diacritics_pattern_matches_ranges(self):
        text = "\u064B\u064F\u0651\u0670\u0610\u06D6\u0640"
        assert AR_DIACRITICS_PATTERN.sub("", text) == ""


class TestFull:
    def test_removes_stopword_tokens_only(self):
        # ما حكم في الصلاة → حكم الصلاه
        assert full("\u0645\u0627 \u062D\u0643\u0645 \u0641\u064A \u0627\u0644\u0635\u0644\u0627\u0629") == "\u062D\u0643\u0645 \u0627\u0644\u0635\u0644\u0627\u0647"

    def test_keeps_words_containing_stopwords(self):
        assert full("المسلم") == "المسلم"

    def test_includes_light_transforms(self):
        # صَلَاةٌ مُنَجَّزَةٌ من المُؤْمِنِينَ → صلاه منجزه المومنين
        # (stopword من removed; ة→ه, ؤ→و per light spec)
        assert full(
            "\u0635\u064E\u0644\u0627\u0629\u064C"
            " \u0645\u064F\u0646\u062C\u0651\u064E\u0632\u0629\u064C"
            " \u0645\u0646"
            " \u0627\u0644\u0645\u0624\u0652\u0645\u0650\u0646\u0650\u064A\u0646\u064E"
        ) == "\u0635\u0644\u0627\u0647 \u0645\u0646\u062C\u0632\u0647 \u0627\u0644\u0645\u0648\u0645\u0646\u064A\u0646"

    def test_idempotent(self):
        s = "\u0645\u0627 \u0647\u064A \u0641\u0631\u0627\u0626\u0636 \u0627\u0644\u0648\u0636\u0648\u0621 \u0641\u064A \u0627\u0644\u0635\u0644\u0627\u0629"
        assert full(full(s)) == full(s)
