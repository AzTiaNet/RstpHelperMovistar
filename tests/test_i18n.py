import gettext
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, 'scripts', 'i18n.py')


class TestTranslations(unittest.TestCase):
    def test_all_strings_translated(self):
        proc = subprocess.run([sys.executable, '-I', SCRIPT, 'check'], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_compile_spanish(self):
        with tempfile.TemporaryDirectory() as tmp:
            mo = os.path.join(tmp, 'es_ES', 'LC_MESSAGES', 'os-rtsphelper.mo')
            subprocess.run([sys.executable, '-I', SCRIPT, 'compile',
                            os.path.join(ROOT, 'lang', 'es_ES.po'), mo], check=True)
            t = gettext.translation('os-rtsphelper', tmp, ['es_ES'])
            self.assertEqual(t.gettext('Allowed clients'), 'Clientes permitidos')
            self.assertEqual(t.gettext('Untranslated string'), 'Untranslated string')


if __name__ == '__main__':
    unittest.main()
