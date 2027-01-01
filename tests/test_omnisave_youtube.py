"""YouTube channels and saved video notes, on made-up videos only."""
import contextlib, io, json, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, 'tools', 'omnisave')
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, 'sync'))
import api, bundle, cli, digest, keys, mcp_server, merge, schema, store, youtube  # noqa: E402

LINK = 'https://www.youtube.com/watch?v=abcDEF12345'
NOTES = ('00:00 The speaker says to split a rerank step from retrieval. 02:10 Use a cross encoder on the top fifty '
         'passages only. 05:30 Measure recall before and after, on thirty real questions. 08:00 Cache scores by '
         'passage so repeated questions cost nothing. 09:40 Keep a plain keyword baseline next to it.')


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.old = os.environ.get('OMNISAVE_DATA')
        cli.demo(self.d)
        os.environ['OMNISAVE_DATA'] = self.d

    def tearDown(self):
        if self.old is None:
            os.environ.pop('OMNISAVE_DATA', None)
        else:
            os.environ['OMNISAVE_DATA'] = self.old
        shutil.rmtree(self.d, ignore_errors=True)

    def save(self, **kw):
        args = dict(url=LINK, title='Reranking in production', channel='Demo Channel', notes=NOTES)
        args.update(kw)
        return youtube.save_video(**args)

    def read(self, name):
        with open(os.path.join(self.d, name), encoding='utf-8') as fh:
            return json.load(fh)

    def call(self, tool, args, remote=False):
        msg = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': tool, 'arguments': args}}
        return mcp_server.answer(msg, remote=remote)[0]


class Links(unittest.TestCase):
    def test_every_form_of_a_video_link_is_one_video(self):
        for u in (LINK, 'https://youtu.be/abcDEF12345?si=xyz', 'youtube.com/shorts/abcDEF12345',
                  'https://m.youtube.com/watch?app=m&v=abcDEF12345&t=90s', 'https://www.youtube.com/live/abcDEF12345'):
            self.assertEqual(youtube.video_id(u), 'abcDEF12345', u)
            self.assertEqual(keys.norm(u), 'yt:abcDEF12345', u)
            self.assertEqual(digest.norm(u), 'yt:abcDEF12345', u)

    def test_other_links_are_not_videos(self):
        for u in ('https://notyoutube.com/watch?v=abcDEF12345', 'https://youtube.com.evil.example/watch?v=abcDEF12345',
                  'https://www.youtube.com/@someone', 'https://www.youtube.com/watch?v=short', '', None):
            self.assertEqual(youtube.video_id(u), '', u)

    def test_channels(self):
        want = ('@aiDotEngineer', 'https://www.youtube.com/@aiDotEngineer')
        for t in ('@aiDotEngineer', 'https://www.youtube.com/@aiDotEngineer/videos', 'youtube.com/@aiDotEngineer'):
            self.assertEqual(youtube.channel_ref(t), want, t)
        for bad in ('AI Engineer', 'https://example.com/@x', 'https://www.youtube.com/watch?v=abcDEF12345', '@a/b'):
            with self.assertRaises(ValueError, msg=bad):
                youtube.channel_ref(bad)


class Videos(Base):
    def test_a_saved_video_is_found_read_and_cited_as_notes(self):
        self.assertIn('Saved:', self.save())
        found = api.find_passages('cross encoder rerank')
        self.assertIn('Reranking in production', found)
        self.assertIn('notes on the video, not quotes', found)
        for form in (LINK, 'https://youtu.be/abcDEF12345?si=1'):
            text = api.read_save(form)
            self.assertIn('not the speaker\'s words', text)
            self.assertIn('Cache scores', text)
        self.assertIn('YouTube: 1 save,', api.library_stats())
        self.assertIn('Reranking in production', api.weekly_digest(7))

    def test_saving_twice_keeps_one_copy(self):
        self.save()
        before = len(store.records(self.d))
        self.assertIn('Already saved', self.save(url='https://youtu.be/abcDEF12345'))
        self.assertIn('Updated', self.save(notes=NOTES + ' 11:00 One more point about latency budgets.'))
        self.assertIn('Updated', self.save(kind='transcript', notes=NOTES))   # the real words beat notes
        self.assertIn('Already saved', self.save(notes=NOTES + ' longer notes do not replace a transcript.' * 5))
        self.assertEqual(len(store.records(self.d)), before)
        self.assertEqual(len(self.read('youtube.json')), 1)

    def test_the_other_saves_stay_and_the_library_passes_its_checks(self):
        before = schema.counts(self.d)
        self.save()
        after = schema.counts(self.d)
        self.assertEqual(schema.compare_counts(before, after), [])
        self.assertEqual(after['YouTube'], 1)
        pr = schema.check_all(self.d)
        self.assertEqual(pr.errors, [])
        site = cli.build_site(self.d)
        pr = schema.Problems()
        with open(os.path.join(site, 'library.json'), encoding='utf-8') as fh:
            schema.check_page_library(json.load(fh), pr)
        self.assertEqual(pr.errors, [])

    def test_a_later_sync_keeps_videos(self):
        self.save()
        export = os.path.join(self.d, 'omnisave-x.json')
        with open(export, 'w', encoding='utf-8') as fh:
            json.dump({'platform': 'X', 'items': [{'url': 'https://x.com/a/status/1000000000000000009',
                                                   'title': 'A new post', 'text': 'A new post about agents.'}]}, fh)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(merge.main(['add', export, '--out', os.path.join(self.d, 'site')]), 0)
        self.assertNotIn('missing youtube', out.getvalue())
        self.assertIn('Reranking in production', api.find_passages('cross encoder rerank'))

    def test_export_and_import_carry_videos_and_channels(self):
        self.save()
        youtube.follow_channel('@aiDotEngineer', 'AI Engineer')
        zipped = bundle.export_bundle(self.d, os.path.join(self.d, 'omnisave-library-test.zip'))
        other = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, other, True)
        bundle.import_bundle(zipped, other)
        self.assertEqual([c['id'] for c in youtube.channels(other)], ['@aiDotEngineer'])
        self.assertIn('Cache scores', store.text_of(other, keys.hk('https://youtu.be/abcDEF12345'), 'YouTube'))

    def test_a_broken_file_is_never_overwritten(self):
        path = os.path.join(self.d, 'fulltext.json')
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write('{"half')
        with self.assertRaisesRegex(ValueError, 'nothing was written'):
            self.save()
        with open(path, encoding='utf-8') as fh:
            self.assertEqual(fh.read(), '{"half')
        self.assertEqual(self.read('youtube.json'), [])

    def test_it_refuses_what_it_did_not_read(self):
        for kw in (dict(notes='A good video.'), dict(url='https://example.com/v'), dict(title=''),
                   dict(channel=''), dict(published='last week'), dict(kind='guess')):
            with self.assertRaises(ValueError, msg=kw):
                self.save(**kw)

    def test_a_long_transcript_is_cut_and_says_so(self):
        out = self.save(kind='transcript', notes='word ' * 20_000)
        self.assertIn('Only the first 60,000 characters were kept', out)


class Server(Base):
    def test_lookup_asks_which_channels_when_there_are_none(self):
        text = self.call('youtube_lookup', {'question': 'reranking'})['result']['content'][0]['text']
        self.assertIn('Ask which channels', text)
        self.assertNotIn('save_video', text)

    def test_lookup_gives_saved_videos_search_links_and_steps(self):
        self.save()
        self.call('follow_channel', {'channel': '@aiDotEngineer', 'name': 'AI Engineer'})
        text = self.call('youtube_lookup', {'question': 'rerank retrieval'})['result']['content'][0]['text']
        self.assertIn('[V1] Reranking in production', text)
        self.assertIn('https://www.youtube.com/@aiDotEngineer/search?query=rerank+retrieval', text)
        self.assertIn('Show transcript', text)
        self.assertIn('Call save_video', text)
        self.assertLess(len(text), 3000)

    def test_removing_a_channel_keeps_its_videos(self):
        self.save()
        youtube.follow_channel('@aiDotEngineer')
        youtube.follow_channel('@AIDOTENGINEER', remove=True)
        self.assertEqual(youtube.channels(self.d), [])
        self.assertIn('Reranking', api.find_passages('cross encoder rerank'))

    def test_over_the_web_address_nothing_can_be_saved(self):
        youtube.follow_channel('@aiDotEngineer')
        text = self.call('youtube_lookup', {'question': 'reranking'}, remote=True)['result']['content'][0]['text']
        self.assertIn('read only', text)
        self.assertNotIn('Call save_video', text)
        for name in ('save_video', 'follow_channel'):
            self.assertIn('Unknown tool', self.call(name, {}, remote=True)['error']['message'])

    def test_long_notes_survive_the_argument_check(self):
        notes = NOTES + ' and more detail' * 300
        out = self.call('save_video', {'url': LINK, 'title': 'T', 'channel': 'C', 'notes': notes})
        self.assertFalse(out['result']['isError'], out)
        self.assertIn(f'{len(notes):,} characters', out['result']['content'][0]['text'])


if __name__ == '__main__':
    unittest.main()
