import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from de_stnr_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        for subject in ('Steuernummer', 'St.-Nr.', 'DE Steuernummer', 'de.stnr', 'German Steuernummer', 'German tax number'):
            with self.subTest(subject=subject):
                self.assertEqual(claims('We validate ' + subject), (True, False))
                self.assertEqual(claims(subject + ' is verified'), (True, False))
                self.assertEqual(claims('We do not check ' + subject), (False, True))
        for text in ('We validate tax number', 'We check VAT', 'Steuernummer support'):
            self.assertEqual(claims(text), (False, False))
        self.assertEqual(claims(prose('```\nvalidate Steuernummer\n```\n~~~\ncheck German Steuernummer\n~~~')), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.de.stnr\nstdnum.de.stnr.validate(x)', 'import stdnum.de.stnr as c\nc.is_valid(x)', 'from stdnum.de import stnr\nstnr.validate(x)', 'from stdnum.de import stnr as c\nc.validate(x)', 'from stdnum.de.stnr import validate as v\nv(x)', 'validate_de_stnr(x)', 'is_valid_stnr(x)', 'check_steuernummer(x)', 'verify_german_steuernummer(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.de.stnr import validate\nvalidate = other\nvalidate(x)', 'from stdnum.de import stnr as c\nc = other\nc.validate(x)', 'import stdnum.de.idnr\nstdnum.de.idnr.validate(x)', 'from stdnum.de.vat import validate as validate_de_stnr\nvalidate_de_stnr(x)', 'import stdnum.de.leitweg as c\nc.validate(x)', 'from stdnum.de import handelsregisternummer as c\nc.validate(x)', 'broken !'):
            self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate Steuernummer.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.de.stnr import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'de_stnr_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-de-stnr-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'README.md').write_text('It does not validate Steuernummer.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            (root / 'app.py').write_text('from stdnum.de.stnr import is_valid\nis_valid(x)\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-de-stnr-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'README.md').write_text('We check Steuernummer.\n')
            self.assertFalse(audit(root)['findings'])
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(subprocess.run(cmd[:-1] + [str(root / 'missing')], env=env, capture_output=True).returncode, 1)

    def test_self_audit_and_version(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-m', 'de_stnr_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))
        result = subprocess.run([sys.executable, '-m', 'de_stnr_validation_claim_audit', 'audit', str(ROOT)], env=env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_interface(self):
        from stdnum.de import stnr as m
        for name in ('compact', 'validate', 'is_valid', 'guess_regions', 'to_regional_number', 'to_country_number', 'format'):
            self.assertTrue(callable(getattr(m, name)))
        for name in ('calc_check_digit', 'calc_check_digits', 'checksum', 'info', 'split', 'mask', 'get_state'):
            self.assertFalse(hasattr(m, name))

    def test_values(self):
        from stdnum.de import stnr as m
        for value, expected in ((' 181/815/0815 5', '18181508155'), ('18181508155', '18181508155'), ('1818150815', '1818150815'), ('181 815 08155', '18181508155'), ('18181508156', '18181508156'), ('1234567890', '1234567890'), ('12345678901', '12345678901'), ('0000000000', '0000000000'), ('4151081508156', '4151081508156')):
            with self.subTest(value=value):
                self.assertEqual(m.validate(value), expected)
                self.assertTrue(m.is_valid(value))
        self.assertEqual(m.validate('201/123/12340', 'Sachsen'), '20112312340')
        self.assertEqual(m.validate('20112312340', 'Bayern'), '20112312340')
        self.assertEqual(m.validate('4151081508156', 'Thuringen'), '4151081508156')
        self.assertEqual(m.compact(' 181/815/0815 5 '), '18181508155')
        self.assertEqual(m.compact('181-815-08155'), '18181508155')
        self.assertEqual(m.compact('abc'), 'abc')
        self.assertEqual(m.format('18181508155'), '181/815/08155')
        self.assertEqual(m.format('1818150815'), '18/181/50815')
        self.assertEqual(m.format('4151081508156'), '4151081508156')
        self.assertIn('Bayern', m.guess_regions('18181508155'))
        self.assertEqual(m.guess_regions('4151081508156'), ['Thüringen'])
        self.assertEqual(m.to_country_number('18181508155', 'Bayern'), '9181081508155')
        self.assertEqual(m.to_regional_number('4151081508156'), '15181508156')

    def test_errors(self):
        from stdnum.de import stnr as m
        from stdnum.exceptions import InvalidComponent, InvalidFormat, InvalidLength
        for error, values in ((InvalidLength, ('136695978', '123456789012', '18181508155555')), (InvalidFormat, ('', 'abcdefghij', '1818150815a', '1234567890123', '4151181508156'))):
            for value in values:
                with self.subTest(value=value):
                    with self.assertRaises(error):
                        m.validate(value)
                    self.assertFalse(m.is_valid(value))
        with self.assertRaises(InvalidFormat):
            m.validate('4151181508156', 'Thuringen')
        with self.assertRaises(InvalidComponent):
            m.validate('20112312340', 'Narnia')
        with self.assertRaises(InvalidComponent):
            m.to_country_number('18181508155', 'Narnia')
