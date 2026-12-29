import os, subprocess, sys, tempfile, time, unittest
from pathlib import Path

TOOL = str(Path(__file__).with_name('recheck'))

def run(notes, *args):
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / 'n.md').write_text(notes)
        p = subprocess.run([sys.executable, TOOL, *args, 'n.md'], cwd=d, capture_output=True, text=True)
        return p.returncode, p.stdout, list(Path(d).iterdir())

class T(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(run('Total: 41. <!-- check: echo 41 -->', '--run')[:2], (0, 'OK    n.md:1: 41\n'))

    def test_stale_is_not_a_substring_match(self):
        for said in ('141', '4.41', '41.5', '-41', '410'):
            code, out, _ = run(f'Total: {said} <!-- check: echo 41 -->', '--run')
            self.assertEqual((code, out[:5]), (1, 'STALE'), said)

    def test_number_inside_the_command_does_not_count(self):
        self.assertEqual(run('Total: 5 <!-- check: echo 41 -->', '--run')[0], 1)

    def test_errors(self):
        for cmd in ('false', 'true', 'printf "1\\n2\\n"'):
            code, out, _ = run(f'Total: 1 <!-- check: {cmd} -->', '--run')
            self.assertEqual((code, out[:5]), (1, 'ERROR'), cmd)

    def test_timeout(self):
        self.assertIn('timed out', run('1 <!-- check: sleep 5 -->', '--run', '--timeout', '0.2')[1])

    def test_timeout_kills_a_pipeline(self):
        start = time.monotonic()
        run('1 <!-- check: sleep 5 | cat -->', '--run', '--timeout', '0.2')
        self.assertLess(time.monotonic() - start, 3)

    def test_listing_runs_nothing(self):
        code, out, files = run('x <!-- check: touch made -->')
        self.assertEqual((code, len(files)), (0, 1))
        self.assertIn('touch made', out)

    def test_approved_runs_only_what_was_allowed(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            env = dict(os.environ, RECHECK_ALLOW=str(d / 'cfg' / 'allowed'))
            def tool(*args):
                p = subprocess.run([sys.executable, TOOL, *args], cwd=d, env=env, capture_output=True, text=True)
                return p.returncode, p.stdout
            (d / 'n.md').write_text('a 41 <!-- check: echo 41 -->\n')
            self.assertEqual(tool('--approved', 'n.md')[1][:4], 'SKIP')
            self.assertEqual(tool('--allow', 'n.md')[0], 0)
            self.assertEqual(tool('--approved', 'n.md'), (0, 'OK    n.md:1: 41\n'))
            (d / 'n.md').write_text('a 41 <!-- check: echo 41 -->\nb <!-- check: touch made -->\n')
            self.assertEqual(tool('--approved', 'n.md')[0], 1)
            self.assertFalse((d / 'made').exists())
            (d / 'other.md').write_text('a 41 <!-- check: echo 41 -->\n')
            self.assertEqual(tool('--approved', 'other.md')[1][:4], 'SKIP')

    def test_until(self):
        note = 'Price: $5 <!-- until: 2026-12-15 -->'
        self.assertEqual(run(note, '--today', '2026-12-15')[:2], (0, 'OK    n.md:1: valid until 2026-12-15\n'))
        code, out, _ = run(note, '--approved', '--today', '2026-12-16')
        self.assertEqual((code, out), (1, 'STALE n.md:1: expired after 2026-12-15, re-check before using: Price: $5\n'))

    def test_until_bad_date_and_allow(self):
        self.assertEqual(run('x <!-- until: soon -->')[0], 1)
        self.assertEqual(run('x <!-- until: -->')[0], 1)
        self.assertNotIn('STALE', run('x <!-- until: 2000-01-01 -->', '--allow')[1])

    def test_until_with_check(self):
        code, out, _ = run('Total: 41 <!-- check: echo 41 --> <!-- until: 2000-01-01 -->', '--run')
        self.assertEqual((code, [l[:5] for l in out.splitlines()]), (1, ['STALE', 'OK   ']))
        # a date inside a command is part of the command, not a mark
        self.assertEqual(run("a <!-- check: echo '<!-- until: 2000-01-01' -->", '--today', '2026-01-01')[0], 0)

    def test_until_in_code_is_an_example(self):
        mark = '<!-- until: 2000-01-01 -->'
        notes = f'```markdown\n- a {mark}\n```\n~~~~\n```\n{mark}\n~~~~\nuse `{mark}` like that\n'
        self.assertEqual(run(notes)[:2], (0, ''))
        self.assertEqual(run(notes + f'b {mark}\n')[0], 1)

    def test_ignore_missing(self):
        self.assertEqual(run('x', '--approved', '--ignore-missing', 'absent.md')[:2], (0, ''))

if __name__ == '__main__':
    unittest.main()
