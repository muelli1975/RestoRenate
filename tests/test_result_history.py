"""Clearing the optional result index must never remove photos."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/restorenate'))
import app


class HistoryTests(unittest.TestCase):
    def test_confirm_cancel_busy_and_failure(self):
        self.assertEqual(app.JOBS_LOG, app.ROOT / 'history/jobs.jsonl')
        with tempfile.TemporaryDirectory(prefix='Überprüfung ') as temp:
            root = Path(temp)
            history = root / 'history/jobs.jsonl'
            history.parent.mkdir()
            history.write_bytes(b'{}')
            photo = root / 'Ergebnis.png'
            photo.write_bytes(b'unchanged')
            gui = Mock(action=False, closing=False, language='de', sources=[],
                       results=[photo], preview_images=[photo], result_records={photo: {}})
            with patch.object(app, 'JOBS_LOG', history), patch.object(app.messagebox, 'askyesno') as ask:
                gui.action = True
                app.Application.clear_history(gui)
                ask.assert_not_called()
                gui.action = False
                ask.return_value = False
                app.Application.clear_history(gui)
                self.assertTrue(history.is_file())
                self.assertEqual(gui.results, [photo])
                ask.return_value = True
                with patch.object(Path, 'unlink', side_effect=PermissionError), patch.object(app.messagebox, 'showerror') as error:
                    app.Application.clear_history(gui)
                    error.assert_called_once()
                self.assertIn(photo, gui.result_records)
                app.Application.clear_history(gui)
                self.assertFalse(history.exists())
                self.assertFalse(gui.results or gui.preview_images or gui.result_records)
                self.assertEqual(photo.read_bytes(), b'unchanged')


if __name__ == '__main__':
    unittest.main()
