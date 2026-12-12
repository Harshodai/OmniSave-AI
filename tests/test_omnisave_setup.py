"""`omnisave setup`: merging into MCP client configs, and the commands for apps with their own CLI."""
import json, os, platform, subprocess, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'omnisave'))
import setup_clients as sc  # noqa: E402


class SetupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = self.tmp.name
        self.data = os.path.join(self.home, '.omnisave')

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, path):
        with open(path, encoding='utf-8') as f:
            return json.load(f)

    def test_merge_keeps_other_servers_and_settings_and_backs_up(self):
        path = sc.config_path('cursor', self.home)
        os.makedirs(os.path.dirname(path))
        with open(path, 'w') as f:
            json.dump({'mcpServers': {'other': {'command': 'x'}}, 'theme': 'dark'}, f)
        out = sc.setup('cursor', self.data, home=self.home)
        self.assertIn('Added OmniSave', out)
        self.assertIn('Restart Cursor', out)
        cfg = self.read(path)
        self.assertEqual(cfg['theme'], 'dark')
        self.assertEqual(cfg['mcpServers']['other'], {'command': 'x'})
        self.assertEqual(cfg['mcpServers']['omnisave']['args'][1:], ['--data', self.data])
        self.assertTrue(os.path.exists(path + '.bak'))
        again = sc.setup('cursor', self.data, home=self.home)
        self.assertIn('Already set up', again)
        self.assertNotIn('Restart', again)

    def test_creates_a_missing_file(self):
        path = sc.config_path('windsurf', self.home)
        sc.setup('windsurf', self.data, home=self.home)
        self.assertIn('omnisave', self.read(path)['mcpServers'])
        self.assertFalse(os.path.exists(path + '.bak'))

    def test_leaves_a_file_with_comments_alone(self):
        path = sc.config_path('gemini', self.home)
        os.makedirs(os.path.dirname(path))
        text = '{\n  // my settings\n  "theme": "dark"\n}\n'
        with open(path, 'w') as f:
            f.write(text)
        out = sc.setup('gemini', self.data, home=self.home)
        self.assertIn('left it alone', out)
        with open(path) as f:
            self.assertEqual(f.read(), text)

    def test_print_changes_nothing(self):
        path = sc.config_path('claude-desktop', self.home)
        out = sc.setup('claude-desktop', self.data, dry=True, home=self.home)
        self.assertIn('Would write', out)
        self.assertFalse(os.path.exists(path))

    def test_commands_for_cli_apps(self):
        cc = sc.command('claude-code', self.data)
        self.assertEqual(cc[:6], ['claude', 'mcp', 'add', 'omnisave', '--scope', 'user'])
        self.assertEqual(cc[-2:], ['--data', self.data])
        self.assertEqual(sc.command('codex', self.data)[:4], ['codex', 'mcp', 'add', 'omnisave'])
        vs = sc.command('vscode', self.data)
        self.assertEqual(vs[:2], ['code', '--add-mcp'])
        self.assertEqual(json.loads(vs[2])['name'], 'omnisave')

    def test_missing_cli_prints_the_command(self):
        with mock.patch.object(sc.shutil, 'which', return_value=None):
            out = sc.setup('codex', self.data, home=self.home)
        self.assertIn('was not found on PATH', out)
        self.assertIn('codex mcp add omnisave', out)

    def test_chatgpt_steps_name_the_tunnel_and_server(self):
        out = sc.setup('chatgpt', self.data, home=self.home)
        self.assertIn('tunnel-client init', out)
        self.assertIn('mcp_server.py', out)
        self.assertIn('No authentication', out)

    def test_overview_and_unknown_app(self):
        self.assertIn('./omnisave setup all', sc.run(None, self.data, home=self.home))
        with self.assertRaises(ValueError):
            sc.run('nope', self.data, home=self.home)

    def test_server_accepts_data_flag(self):
        lib = os.path.join(self.home, 'lib')
        sys.path.insert(0, os.path.join(ROOT, 'tools', 'omnisave'))
        import cli
        cli.demo(lib)
        msgs = '\n'.join(json.dumps(m) for m in [
            {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18'}},
            {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {'name': 'library_stats', 'arguments': {}}}])
        env = {k: v for k, v in os.environ.items() if k != 'OMNISAVE_DATA'}
        r = subprocess.run([sys.executable] + sc.server_args(lib), input=msgs + '\n', capture_output=True,
                           text=True, env=env, timeout=60)
        reply = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertIn(lib, reply['result']['content'][0]['text'])


if __name__ == '__main__':
    unittest.main()
