"""YouTube channels and saved video notes, on made-up videos only."""
import contextlib, io, json, os, shutil, subprocess, sys, tempfile, unittest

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
        for bad in ('AI Engineer', 'https://example.com/@x', 'https://www.youtube.com/watch?v=abcDEF12345', '@a/b',
                    '@<script>', '@two words'):
            with self.assertRaises(ValueError, msg=bad):
                youtube.channel_ref(bad)

    def test_older_channel_links_and_handles_in_any_script(self):
        self.assertEqual(youtube.channel_ref('https://www.youtube.com/c/DemoName/videos'),
                         ('c/DemoName', 'https://www.youtube.com/c/DemoName'))
        self.assertEqual(youtube.channel_ref('youtube.com/user/DemoUser')[0], 'user/DemoUser')
        self.assertEqual(youtube.channel_ref('@हिन्दीचैनल')[0], '@हिन्दीचैनल')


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
        self.assertIn('author and link', api.weekly_digest(7))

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
                   dict(channel=''), dict(published='last week'), dict(published='2026-13-45'), dict(kind='guess')):
            with self.assertRaises(ValueError, msg=kw):
                self.save(**kw)

    def kept(self):
        return self.read('platforms/youtube.json' if os.path.isdir(os.path.join(self.d, 'platforms'))
                         else 'youtube.json')

    def text(self):
        return store.text_of(self.d, keys.hk('https://youtu.be/abcDEF12345'), 'YouTube')

    def test_a_part_read_is_marked_and_the_rest_can_be_added(self):
        self.assertIn('partly read: 0:00-6:00', self.save(covers='0:00-6:00'))
        self.assertIn('Only part of the video was read: 0:00-6:00.', self.text())
        self.assertIn('only 0:00-6:00 was read', youtube.lookup('cross encoder rerank'))
        later = '12:00 A later chapter on latency budgets for the reranking step, measured per request. ' * 3
        self.assertIn('Added that part', self.save(covers='12:00-15:00', notes=later))
        self.assertIn('Only part of the video was read: 0:00-6:00; 12:00-15:00.', self.text())
        self.assertIn('cross encoder', self.text())
        self.assertIn('latency budgets', self.text())
        self.assertIn('Already saved', self.save(covers='12:00-15:00', notes=later))
        self.assertEqual(self.text().count('Only part of the video'), 1)
        self.assertIn('Already saved', self.save(covers='12:00-15:00', notes=later * 4))
        self.assertIn('cross encoder', self.text())   # a longer re-read of one part drops none of the others

    def test_the_whole_video_replaces_a_part_and_never_the_other_way(self):
        self.save(covers='0:00-6:00')
        short = 'The whole talk, briefly: rerank after retrieval, cache the scores, and keep a keyword baseline. ' * 3
        self.assertIn('Updated', self.save(notes=short))
        self.assertNotIn('Only part', self.text())
        self.assertNotIn('only', youtube.lookup('rerank baseline').split('[V1]')[1].split('\n')[0])
        self.assertIn('Already saved', self.save(covers='0:00-6:00', notes=NOTES * 3))
        self.assertIn('Already saved', self.save(kind='transcript', covers='0:00-6:00', notes=NOTES * 3))
        self.assertEqual(len(self.kept()), 1)

    def test_two_apps_saving_at_once_lose_nothing(self):
        code = ('import sys; sys.path.insert(0, sys.argv[1]); import youtube; '
                'youtube.save_video(url="https://youtu.be/video%06d" % int(sys.argv[2]), title="t", channel="c", '
                'notes=sys.argv[3], d=sys.argv[4])')
        runs = [subprocess.Popen([sys.executable, '-c', code, TOOLS, str(i), NOTES, self.d],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) for i in range(8)]
        for p in runs:
            err = p.communicate(timeout=60)[1]
            self.assertEqual(p.returncode, 0, err.decode(errors='replace')[-400:])
        self.assertEqual(len(self.kept()), 8)
        self.assertEqual(schema.counts(self.d)['YouTube'], 8)

    def test_the_videos_command_shows_what_was_kept_and_fails_on_a_lost_text(self):
        self.save(covers='chapters 1-2')
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertFalse(cli.main(['videos']))
        self.assertIn('Reranking in production (Demo Channel): video notes, only chapters 1-2', out.getvalue())
        with open(os.path.join(self.d, 'fulltext.json'), 'w', encoding='utf-8') as fh:
            fh.write('{}')
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(['videos']), 1)
        self.assertIn('no notes kept', out.getvalue())

    def test_a_long_transcript_is_cut_and_says_so(self):
        out = self.save(kind='transcript', notes='word ' * (youtube.MAX_TEXT // 5 + 1000))
        self.assertIn(f'Only the first {youtube.MAX_TEXT:,} characters were kept', out)


class Server(Base):
    def test_lookup_asks_which_channels_when_there_are_none(self):
        text = self.call('youtube_lookup', {'question': 'reranking'})['result']['content'][0]['text']
        self.assertIn('Ask which channels', text)
        self.assertNotIn('save_video', text)

    def test_a_post_about_the_question_beats_a_long_text_with_every_word(self):
        filler = 'Gardens need water and patience through the dry months of the year. ' * 9
        recs = [{'platform': 'LinkedIn', 'title': t, 'url': f'https://www.linkedin.com/feed/update/urn:li:activity:{n}'}
                for n, t in ((1, 'A year in my garden'), (2, 'Data engineer interview guide'),
                             *((n, f'Note {n}') for n in range(3, 43)))]
        # word rarity only means something in a library of some size; "senior" and "preparation" are common in it
        other = {store.rec_key(x): 'A senior cook on meal preparation for a busy week.' for x in recs[2:]}
        for name, obj in (('library.json', recs), ('posts.json', {
                **other, store.rec_key(recs[0]): filler + 'A senior data engineer gave interview preparation tips.',
                store.rec_key(recs[1]): 'Data engineer interview: what I was asked, and how I got ready.'})):
            with open(os.path.join(self.d, name), 'w', encoding='utf-8') as fh:
                json.dump(obj, fh)
        out = api.find_passages('senior data engineer interview preparation')
        self.assertLess(out.index('Data engineer interview guide'), out.index('A year in my garden'))
        out = api.search_saves('senior data engineer interview preparation')   # a keyword search: every word first
        self.assertLess(out.index('A year in my garden'), out.index('Data engineer interview guide'))

    def test_the_digest_includes_recent_posts_from_sites_without_save_dates(self):
        from datetime import date
        today = date.today().isoformat()
        recs = [{'platform': p, 'title': t, 'url': f'https://x.example/{t}', 'topic': 'Agents', 'published': day, 'saved': saved}
                for p, t, day, saved in (('Substack', 'dated', today, today), ('LinkedIn', 'recent', today, ''),
                                         ('LinkedIn', 'old', '2020-01-01', ''))]
        with open(os.path.join(self.d, 'library.json'), 'w', encoding='utf-8') as fh:
            json.dump(recs, fh)
        out = api.weekly_digest(31)
        self.assertIn('1 new saves of 3, and 1 posted', out)
        self.assertIn(f'LinkedIn, posted {today}', out)
        self.assertNotIn('example/old', out)

    def test_the_digest_shows_every_topic_before_it_is_cut(self):
        from datetime import date
        recs = [{'platform': 'Substack', 'title': f'{t} note {n}', 'url': f'https://x.substack.com/p/{t}-{n}', 'topic': t,
                 'author': 'A. Writer', 'saved': date.today().isoformat(), 'gist': 'Some words on it. ' * 8}
                for t, many in (('Agents', 60), ('Cooking', 2)) for n in range(many)]
        with open(os.path.join(self.d, 'library.json'), 'w', encoding='utf-8') as fh:
            json.dump(recs, fh)
        out = api.weekly_digest(31)
        self.assertLess(out.index('Cooking note 1'), 1500)
        self.assertIn('more not shown', out)
        self.assertLessEqual(len(out), api.MAX_CHARS)

    def test_an_empty_library_says_so_in_the_digest(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ['OMNISAVE_DATA'] = d
            self.assertIn('is empty', api.weekly_digest(31))
            os.environ['OMNISAVE_DATA'] = self.d

    def test_a_made_up_topic_does_not_hide_the_saves(self):
        for out in (api.find_passages('rag evaluation', topic='Zebra evals'), api.search_saves('rag', topic='Zebra evals'),
                    api.list_saves(topic='Zebra evals')):
            self.assertIn('No topic is called "Zebra evals"', out)
            self.assertIn('Five ways to evaluate a RAG system', out)

    def test_passages_say_which_youtube_step_comes_next(self):
        self.assertIn('none chosen yet', api.find_passages('rag evaluation'))
        youtube.follow_channel('@DemoChannel', name='Demo Channel')
        out = api.find_passages('rag evaluation')
        self.assertIn('your next call is youtube_lookup', out)
        self.assertIn('Demo Channel', out.split('\n', 1)[0])

    def test_lookup_gives_saved_videos_search_links_and_steps(self):
        self.save()
        self.call('follow_channel', {'channel': '@aiDotEngineer', 'name': 'AI Engineer'})
        text = self.call('youtube_lookup', {'question': 'rerank retrieval'})['result']['content'][0]['text']
        self.assertIn('[V1] Reranking in production', text)
        self.assertIn('https://www.youtube.com/@aiDotEngineer/search?query=rerank+retrieval', text)
        self.assertIn('Show transcript', text)
        self.assertIn('Call save_video', text)
        self.assertIn('watch?v=ID', text)
        self.assertIn('remove=true', text)
        self.assertLess(len(text), 3000)

    def test_lookup_takes_a_followed_channels_name(self):
        youtube.follow_channel('@aiDotEngineer', 'AI Engineer')
        youtube.follow_channel('@DemoOther', 'Demo Other')
        text = youtube.lookup('reranking', channel='ai engineer')
        self.assertIn('/@aiDotEngineer/search', text)
        self.assertNotIn('DemoOther', text)
        youtube.follow_channel('@DemoNoName')
        self.assertIn('/@DemoNoName/search', youtube.lookup('reranking', channel='Demo No Name'))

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
        out = self.call('save_video', {'url': LINK, 'title': 'T', 'channel': 'C', 'covers': 'full', 'notes': notes})
        self.assertFalse(out['result']['isError'], out)
        self.assertIn(f'{len(notes):,} characters', out['result']['content'][0]['text'])


if __name__ == '__main__':
    unittest.main()
