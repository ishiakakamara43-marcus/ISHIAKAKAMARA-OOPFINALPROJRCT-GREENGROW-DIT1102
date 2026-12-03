import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import i18n
from app.services.i18n import FR, LANGUAGES, normalize_language, tr


class I18nTests(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("English")

    def test_english_is_unchanged(self):
        i18n.set_language("English")
        for s in ("Dashboard", "Showing 3 of 9 record(s)", "anything at all", ""):
            self.assertEqual(tr(s), s)

    def test_language_names(self):
        self.assertEqual(LANGUAGES, ("English", "Français"))
        for raw in ("French", "fr", "Francais", "Français"):
            self.assertEqual(normalize_language(raw), "Français")
        for raw in (None, "", "English", "de"):
            self.assertEqual(normalize_language(raw), "English")

    def test_exact_phrases(self):
        i18n.set_language("Français")
        self.assertEqual(tr("Settings"), "Paramètres")
        self.assertEqual(tr("Log Out"), "Se déconnecter")
        self.assertEqual(tr("Save Preferences"), "Enregistrer les préférences")

    def test_dynamic_sentences(self):
        i18n.set_language("Français")
        cases = {
            "Showing 5 of 20 record(s)": "Affichage de 5 sur 20 enregistrement(s)",
            " 3 Alerts": " 3 alertes",
            "↑ 4 active": "↑ 4 actifs",
            "Delete 'Tomato A'?\nThis cannot be undone.": "Supprimer « Tomato A » ?\nCette action est irréversible.",
            "Name is required.": "Le champ « Nom » est obligatoire.",
            "Add Greenhouse": "Ajouter : Serre",
            "Search greenhouses...": "Rechercher : serres...",
            "Schedule – March 05, 2026": "Programme – 05 mars 2026",
            "Mar 05, 2026": "05 mars 2026",
            "Role 'Viewer' cannot create records.": "Le rôle « Lecteur » ne peut pas créer d'enregistrements.",
            "✉  No email set": "✉  Aucun e-mail",
            "Nov 29, 2026 21:40": "29 nov. 2026 21:40",
        }
        for src, want in cases.items():
            self.assertEqual(tr(src), want, src)

    def test_rich_text_keeps_tags(self):
        i18n.set_language("Français")
        self.assertEqual(tr("<b>Categories:</b>"), "<b>Catégories :</b>")
        out = tr("<b style='color:#14532D;'>Your system is up to date!</b><br><span style='x'>GreenGrow</span>")
        self.assertIn("<b style='color:#14532D;'>Votre système est à jour !</b>", out)
        self.assertIn("<span style='x'>GreenGrow</span>", out)

    def test_qt_mnemonics(self):
        i18n.set_language("Français")
        self.assertEqual(tr("&Yes"), "&Oui")

    def test_unknown_text_is_left_alone(self):
        i18n.set_language("Français")
        for s in ("Kambia, Sierra Leone", "Tomatoes", "GH-01", "12:30"):
            self.assertEqual(tr(s), s)

    def test_every_phrase_has_a_translation(self):
        for en, fr in FR.items():
            self.assertTrue(fr.strip(), en)


if __name__ == "__main__":
    unittest.main()
