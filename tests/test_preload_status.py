"""The device and selection status share one line in the model download dialog."""
import unittest
from unittest.mock import patch

import language


class PreloadStatusTests(unittest.TestCase):
    def test_device_and_empty_selection(self):
        for lang, expected in (('de', 'Berechnung: NVIDIA · Keine Auswahl'),
                               ('en', 'Compute: NVIDIA · Nothing selected')):
            with self.subTest(lang=lang), patch.object(language, '_current_language', lang):
                device = language.translate('Berechnung: {0}', 'NVIDIA')
                self.assertEqual(device + ' · ' + language.translate('Keine Auswahl'), expected)
