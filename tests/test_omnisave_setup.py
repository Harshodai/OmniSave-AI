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
            out = sc.setup('vscode', self.data, home=self.home)
        self.assertIn('was not found on PATH', out)
        self.assertIn('code --add-mcp', out)

    def toml(self):
        with open(sc.codex_config(self.home), encoding='utf-8') as f:
            text = f.read()
        try:
            import tomllib
        except ImportError:  # Python 3.10
            return text, None
        return text, tomllib.loads(text)

    def test_codex_without_its_cli_writes_its_config_and_keeps_the_rest(self):
        path = sc.codex_config(self.home)
        os.makedirs(os.path.dirname(path))
        with open(path, 'w') as f:
            f.write('model = "gpt-x"\n\n[mcp_servers.other]\ncommand = "x"\n')
        with mock.patch.object(sc.shutil, 'which', return_value=None):
            out = sc.setup('codex', self.data, home=self.home)
        self.assertIn('Added OmniSave', out)
        self.assertIn('ChatGPT desktop app', out)
        text, cfg = self.toml()
        self.assertIn('[mcp_servers.other]', text)
        if cfg:
            self.assertEqual(cfg['model'], 'gpt-x')
            self.assertEqual(cfg['mcp_servers']['omnisave']['args'][1:], ['--data', self.data])
        self.assertTrue(os.path.exists(path + '.bak'))
        with mock.patch.object(sc.shutil, 'which', return_value=None):
            self.assertIn('Already set up', sc.setup('codex', self.data, home=self.home))
            other = os.path.join(self.home, 'lib two')
            self.assertIn('Updated OmniSave', sc.setup('codex', other, home=self.home))
        text, cfg = self.toml()
        self.assertEqual(text.count('[mcp_servers.omnisave]'), 1)
        if cfg:
            self.assertEqual(cfg['mcp_servers']['omnisave']['args'][-1], other)
            self.assertEqual(cfg['mcp_servers']['other'], {'command': 'x'})

    def test_chatgpt_sets_up_codex_and_names_the_tunnel(self):
        with mock.patch.object(sc.shutil, 'which', return_value=None):
            out = sc.setup('chatgpt', self.data, home=self.home)
        self.assertIn('Free, Go, Plus or Pro', out)
        self.assertIn('ChatGPT desktop app', out)
        self.assertTrue(os.path.exists(sc.codex_config(self.home)))
        self.assertIn('tunnel-client init', out)
        self.assertIn('mcp_server.py', out)
        self.assertIn('No authentication', out)

    def test_launcher_refuses_old_python_with_a_clear_message(self):
        with open(os.path.join(ROOT, 'omnisave'), encoding='utf-8') as f:
            src = f.read()
        fake = mock.MagicMock()
        fake.version_info = (3, 9, 6)
        fake.executable = '/usr/bin/python3'
        fake.argv = ['omnisave', 'setup']
        fake.exit.side_effect = SystemExit
        with self.assertRaises(SystemExit):
            exec(compile(src.replace('import os, runpy, sys', 'import os, runpy'), 'omnisave', 'exec'),
                 {'sys': fake, '__file__': os.path.join(ROOT, 'omnisave')})
        msg = fake.exit.call_args[0][0]
        self.assertIn('Python 3.10 or newer', msg)
        self.assertIn('3.9', msg)

    def test_overview_and_unknown_app(self):
        self.assertIn('./omnisave setup all', sc.run(None, self.data, home=self.home))
        with self.assertRaises(ValueError):
            sc.run('nope', self.data, home=self.home)

    # ---------- Antigravity ----------
    def test_antigravity_writes_its_documented_config(self):
        path = sc.config_path('antigravity', self.home)
        self.assertEqual(path, os.path.join(self.home, '.gemini', 'config', 'mcp_config.json'))
        self.assertFalse(sc.found('antigravity', self.home))
        os.makedirs(os.path.dirname(path))
        self.assertTrue(sc.found('antigravity', self.home))
        with open(path, 'w') as f:
            json.dump({'mcpServers': {'other': {'command': 'x'}}}, f)
        out = sc.setup('antigravity', self.data, home=self.home, rules=False)
        self.assertIn('Added OmniSave', out)
        self.assertIn('MCP Servers', out)
        cfg = self.read(path)
        self.assertEqual(cfg['mcpServers']['other'], {'command': 'x'})
        self.assertEqual(cfg['mcpServers']['omnisave']['args'][1:], ['--data', self.data])
        self.assertIn('Already set up', sc.setup('antigravity', self.data, home=self.home, rules=False))

    def test_antigravity_updates_the_older_file_only_if_it_exists(self):
        old = sc.legacy_antigravity_config(self.home)
        sc.setup('antigravity', self.data, home=self.home, rules=False)
        self.assertFalse(os.path.exists(old))
        os.makedirs(os.path.dirname(old))
        with open(old, 'w') as f:
            json.dump({'mcpServers': {}}, f)
        other = os.path.join(self.home, 'lib two')
        out = sc.setup('antigravity', other, home=self.home, rules=False)
        self.assertIn('Older Antigravity file', out)
        self.assertEqual(self.read(old)['mcpServers']['omnisave']['args'][-1], other)

    def test_all_picks_up_antigravity(self):
        os.makedirs(os.path.join(self.home, '.gemini', 'antigravity'))
        with mock.patch.object(sc.shutil, 'which', return_value=None):   # don't touch this machine's apps
            out = sc.run('all', self.data, home=self.home)
        self.assertIn('Antigravity:', out)
        self.assertIn('omnisave', self.read(sc.config_path('antigravity', self.home))['mcpServers'])
        self.assertIn('setup antigravity', sc.run(None, self.data, home=self.home))

    # ---------- the check-my-saves-first rule ----------
    def rules_file(self, app):
        with open(sc.rules_path(app, self.home), encoding='utf-8') as f:
            return f.read()

    def test_claude_means_both_claude_apps(self):
        with mock.patch.object(sc, 'found', lambda a, home=None: a != 'claude-code'):
            out = sc.run('claude', '/data', dry=True, home=tempfile.mkdtemp())
        self.assertIn('Claude Desktop', out)
        self.assertNotIn('Claude Code', out)
        with mock.patch.object(sc, 'found', lambda a, home=None: True):
            out = sc.run('claude', '/data', dry=True, home=tempfile.mkdtemp())
        self.assertIn('Claude Code', out)
        self.assertNotIn('Cursor', out)

    def test_suggestions_come_from_the_digest(self):
        import mcp_server
        digest = mcp_server.BY_NAME['weekly_digest']['description']
        for text in (sc.rule_text(), mcp_server.INSTRUCTIONS, digest):
            self.assertIn('build next', text)
            self.assertIn('days=31', text)

    def test_question_and_query_are_taken_for_each_other(self):
        import mcp_server
        find, search = mcp_server.BY_NAME['find_passages'], mcp_server.BY_NAME['search_saves']
        self.assertEqual(mcp_server.clean_args(find, {'query': 'rag'}), {'question': 'rag'})
        self.assertEqual(mcp_server.clean_args(search, {'question': 'rag'}), {'query': 'rag'})
        with self.assertRaises(ValueError):
            mcp_server.clean_args(find, {})

    def test_rule_paths_follow_each_apps_docs(self):
        h = self.home
        self.assertEqual(sc.rules_path('claude-code', h), os.path.join(h, '.claude', 'CLAUDE.md'))
        self.assertEqual(sc.rules_path('codex', h), os.path.join(h, '.codex', 'AGENTS.md'))
        self.assertEqual(sc.rules_path('chatgpt', h), os.path.join(h, '.codex', 'AGENTS.md'))
        self.assertEqual(sc.rules_path('antigravity', h), os.path.join(h, '.gemini', 'GEMINI.md'))
        self.assertEqual(sc.rules_path('gemini', h), os.path.join(h, '.gemini', 'GEMINI.md'))
        self.assertIsNone(sc.rules_path('claude-desktop', h))
        over = os.path.join(h, '.codex', 'AGENTS.override.md')
        os.makedirs(os.path.dirname(over))
        open(over, 'w').close()
        self.assertTrue(sc.rules_path('codex', h).endswith('AGENTS.md'))   # empty override is ignored by Codex
        with open(over, 'w') as f:
            f.write('my rules\n')
        self.assertEqual(sc.rules_path('codex', h), over)

    def test_rule_is_added_once_and_keeps_the_rest_of_the_file(self):
        path = sc.rules_path('antigravity', self.home)
        os.makedirs(os.path.dirname(path))
        with open(path, 'w') as f:
            f.write('# My rules\nAlways use metric units.\n')
        out = sc.setup('antigravity', self.data, home=self.home)
        self.assertIn('Added the saved-posts-first rule', out)
        text = self.rules_file('antigravity')
        self.assertTrue(text.startswith('# My rules\nAlways use metric units.\n'))
        self.assertEqual(text.count(sc.START), 1)
        self.assertIn('find_passages', text)
        self.assertIn('not verified', text)
        self.assertTrue(os.path.exists(path + '.bak'))
        again = sc.setup('gemini', self.data, home=self.home)   # Gemini CLI shares the file
        self.assertIn('Rule already in', again)
        self.assertEqual(self.rules_file('antigravity').count(sc.START), 1)

    def test_an_old_rule_is_replaced_in_place(self):
        path = sc.rules_path('claude-code', self.home)
        os.makedirs(os.path.dirname(path))
        with open(path, 'w') as f:
            f.write(f'before\n\n{sc.START}\nold wording\n{sc.END}\n\nafter\n')
        with mock.patch.object(sc.shutil, 'which', return_value=None):
            out = sc.setup('claude-code', self.data, home=self.home)
        self.assertIn('Updated the saved-posts-first rule', out)
        text = self.rules_file('claude-code')
        self.assertNotIn('old wording', text)
        self.assertTrue(text.startswith('before\n\n' + sc.START))
        self.assertTrue(text.endswith(sc.END + '\n\nafter\n'))

    def test_chatgpt_rule_goes_to_codex_agents_md_and_is_printed_for_the_tunnel(self):
        with mock.patch.object(sc.shutil, 'which', return_value=None):
            out = sc.setup('chatgpt', self.data, home=self.home)
        self.assertIn('find_passages', self.rules_file('chatgpt'))
        self.assertIn('Custom instructions', out)

    def test_apps_without_a_rules_file_get_text_to_paste(self):
        out = sc.setup('claude-desktop', self.data, home=self.home)
        self.assertIn('Instructions for Claude', out)
        self.assertIn('find_passages', out)
        self.assertNotIn('`', out.split('paste this into')[1])

    def test_print_and_no_rules_leave_the_rules_file_alone(self):
        path = sc.rules_path('antigravity', self.home)
        out = sc.setup('antigravity', self.data, dry=True, home=self.home)
        self.assertIn('Would add this rule', out)
        self.assertFalse(os.path.exists(path))
        sc.run('antigravity', self.data, home=self.home, rules=False)
        self.assertFalse(os.path.exists(path))

    def test_server_instructions_say_check_saves_first_and_attribute(self):
        import mcp_server
        self.assertIn('find_passages', mcp_server.INSTRUCTIONS)
        self.assertIn('first', mcp_server.INSTRUCTIONS)
        self.assertIn('not verified', mcp_server.INSTRUCTIONS)
        self.assertLess(len(mcp_server.INSTRUCTIONS), 1200)   # sent in every session: keep it small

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
