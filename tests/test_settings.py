import json
import tempfile
import unittest
from pathlib import Path

from antropo import settings as st


class SettingsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "sub" / "settings.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_defaults_when_missing(self):
        s = st.load(self.path)
        self.assertEqual((s.theme, s.default_equation, s.default_target_fat_pct), ("caramelo", "guedes", 20.0))

    def test_save_and_load_roundtrip(self):
        s = st.Settings(theme="grafite", custom_accent="#112233", reports_dir="C:/Relatorios", professional_name="Fulano")
        st.save(s, self.path)
        self.assertEqual(st.load(self.path), s)

    def test_custom_accent_overrides_palette(self):
        c = st.Settings(custom_accent="#112233").colors()
        self.assertEqual(c["accent"], "#112233")
        self.assertEqual(c["sidebar"], st.PALETTES["caramelo"]["sidebar"])
        self.assertEqual(st.Settings().colors()["accent"], "#8A4B24")

    def test_corrupted_file_falls_back_to_defaults(self):
        self.path.parent.mkdir(parents=True)
        for content in ("{nao e json", "[1,2]", ""):
            self.path.write_text(content, encoding="utf-8")
            self.assertEqual(st.load(self.path), st.Settings())

    def test_invalid_field_is_replaced_but_valid_ones_kept(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps({"theme": "inexistente", "professional_name": "Ana", "extra": 1}), encoding="utf-8")
        s = st.load(self.path)
        self.assertEqual((s.theme, s.professional_name), ("caramelo", "Ana"))

    def test_validation_on_save(self):
        for bad in (dict(theme="x"), dict(custom_accent="azul"), dict(report_language="fr"),
                    dict(default_target_fat_pct=0), dict(default_target_fat_pct=100)):
            with self.subTest(bad), self.assertRaises(ValueError):
                st.save(st.Settings(**bad), self.path)
        self.assertFalse(self.path.exists())

    def test_every_palette_has_same_keys(self):
        keys = {frozenset(p) for p in st.PALETTES.values()}
        self.assertEqual(len(keys), 1)

    def test_default_folders(self):
        s = st.Settings()
        self.assertEqual(s.resolved_reports_dir().name, "Relatórios")
        self.assertEqual(st.Settings(reports_dir="/x/y").resolved_reports_dir(), Path("/x/y"))




class DarkAndFontTest(unittest.TestCase):
    def test_dark_ui_colors_but_pdf_stays_light(self):
        s = st.Settings(dark_mode=True)
        self.assertNotEqual(s.ui_colors()["background"], s.colors()["background"])
        self.assertEqual(s.colors()["background"], st.Settings().colors()["background"])
        self.assertEqual(s.colors().get("surface"), None)             # o PDF não recebe cores escuras
        self.assertEqual(st.Settings().ui_colors()["surface"], "#FFFFFF")
        self.assertNotEqual(s.ui_colors()["accent_text"], s.ui_colors()["accent"])   # mais clara no escuro

    def test_font_size_validation(self):
        st.Settings(font_size=17).validate()
        for bad in (9, 25, True, "13"):
            with self.assertRaises(ValueError):
                st.Settings(font_size=bad).validate()

    def test_stylesheet_has_no_leftover_placeholders(self):
        from antropo.ui.theme import stylesheet
        for dark in (False, True):
            s = st.Settings(dark_mode=dark)
            css = stylesheet(s.ui_colors(), 15)
            self.assertNotIn("{c[", css)
            self.assertIn("font-size: 15px", css)
            self.assertEqual(css.count("{") , css.count("}"))


    def test_dark_follows_each_palette(self):
        seen = set()
        for key in st.PALETTES:
            c = st.Settings(theme=key, dark_mode=True).ui_colors()
            seen.add(c["background"])
            self.assertLess(int(c["background"][1:3], 16), 0x30)     # fundo realmente escuro
            self.assertGreater(int(c["text"][1:3], 16), 0xC0)        # texto claro
        self.assertEqual(len(seen), len(st.PALETTES))


if __name__ == "__main__":
    unittest.main()
