import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools', 'omnisave'))
import api, people, store, youtube  # noqa: E402

SAVE = {'platform': 'LinkedIn', 'title': 'Loops beat prompts', 'gist': '', 'author': 'Ada Example', 'source': 'post',
        'url': 'https://www.linkedin.com/feed/update/urn:li:activity:1', 'published': '2026-01-02', 'saved': ''}
NOTES = 'The speaker explains that a verification loop matters more than a clever prompt. ' * 4


class PeopleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ['OMNISAVE_DATA'] = self.tmp.name
        self.d = store.data_dir()
        with open(os.path.join(self.d, 'linkedin.json'), 'w') as fh:
            json.dump([SAVE], fh)

    def tearDown(self):
        self.tmp.cleanup()
        os.environ.pop('OMNISAVE_DATA', None)

    def follow(self):
        return people.follow_person('Ada Example', '@adaexample', '@ada_x', d=self.d)

    def test_follow_lists_their_existing_saves_and_says_what_to_read(self):
        out = self.follow()
        self.assertIn('1 LinkedIn', out)
        self.assertIn('save_post', out)
        self.assertEqual(youtube.channels(self.d)[0]['name'], 'Ada Example')

    def test_save_post_only_for_followed_handles_and_once(self):
        self.follow()
        with self.assertRaises(ValueError):
            people.save_post('https://x.com/stranger/status/5', 'hello', d=self.d)
        self.assertIn('1 new', people.save_post('https://x.com/ada_x/status/5', 'Ship the eval first', d=self.d))
        self.assertIn('0 new', people.save_post('https://x.com/Ada_X/status/5', 'Ship the eval first', d=self.d))
        found = api.find_passages('eval', person='Ada Example')
        self.assertIn('https://x.com/ada_x/status/5', found)

    def test_save_post_says_what_is_wrong(self):
        people.follow_person('Ada Example', instagram='@ada.ig', x='@ada_x', d=self.d)
        with self.assertRaisesRegex(ValueError, 'give the author'):
            people.save_post('https://www.instagram.com/p/Zz1/', 'hello', d=self.d)
        with self.assertRaisesRegex(ValueError, 'published'):
            people.save_post('https://x.com/ada_x/status/5', 'hello', published='2026-99-99', d=self.d)
        self.assertEqual(api.list_saves(platform='X'), 'No saves (X).')

    def test_an_import_waits_for_a_save_in_progress(self):
        import threading
        done = []
        with youtube._locked(self.d):
            t = threading.Thread(target=lambda: done.append(api.import_saves([])))
            t.start()
            t.join(0.3)
            self.assertEqual(done, [])
        t.join(5)
        self.assertEqual(len(done), 1)

    def test_unknown_person_is_an_error(self):
        with self.assertRaises(ValueError):
            api.search_saves('loops', person='nobody')

    def test_corpus_tags_person_source_and_link(self):
        self.follow()
        people.save_post('https://x.com/ada_x/status/5', 'Ship the eval first', d=self.d)
        path, n, per = people.corpus(self.d)
        with open(path) as fh:
            rows = [json.loads(x) for x in fh]
        self.assertEqual((n, per), (2, {'Ada Example': 2}))
        self.assertEqual({r['platform'] for r in rows}, {'LinkedIn', 'X'})
        self.assertTrue(all(r['url'] and r['person'] == ['Ada Example'] for r in rows))

    def test_a_listed_video_takes_notes_once_read(self):
        url = 'https://youtu.be/abcdefghijk'
        people.add(self.d, [({'platform': 'YouTube', 'title': 'Loops', 'gist': '', 'author': 'Ada Example',
                              'source': youtube.UNREAD + ' · followed', 'url': url, 'published': '1yr', 'saved': ''}, '')])
        self.assertEqual(youtube.check(self.d)[1], [])
        out = youtube.save_video(url, 'Loops', 'Ada Example', NOTES, covers='0:00-6:00', d=self.d)
        self.assertNotIn('Already saved', out)
        rec = json.load(open(os.path.join(self.d, 'youtube.json')))[0]
        self.assertEqual(rec['source'], 'video notes · followed')
        self.assertIn('Already saved', youtube.save_video(url, 'Loops', 'Ada Example', NOTES, covers='0:00-6:00', d=self.d))


if __name__ == '__main__':
    unittest.main()
