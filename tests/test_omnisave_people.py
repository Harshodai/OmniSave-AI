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
        return people.follow_person('Ada Example', youtube_channel='@adaexample', x='@ada_x', d=self.d)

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

    def test_any_profile_link_is_understood(self):
        for link, want in {
            'https://www.linkedin.com/in/Ada-Example/?locale=en_US': ('linkedin', 'in/ada-example'),
            'linkedin.com/in/ada/recent-activity/all/': ('linkedin', 'in/ada'),
            'https://de.linkedin.com/in/jos%C3%A9-x': ('linkedin', 'in/josé-x'),
            'https://www.linkedin.com/company/acme/posts/': ('linkedin', 'company/acme'),
            'https://x.com/ada_x?s=20': ('x', 'ada_x'), 'twitter.com/ada_x/status/5': ('x', 'ada_x'),
            'https://www.instagram.com/ada.ig/': ('instagram', 'ada.ig'),
            'https://www.youtube.com/@adaexample/videos': ('youtube', 'https://www.youtube.com/@adaexample'),
            'https://ada.substack.com/archive': ('substack', 'https://ada.substack.com'),
            'https://substack.com/@ada': ('substack', 'https://substack.com/@ada'),
            'https://medium.com/@ada/about': ('medium', 'https://medium.com/@ada'),
            'https://ada.medium.com/': ('medium', 'https://medium.com/@ada'),
            'https://ada.example/blog/': ('site', 'https://ada.example/blog')}.items():
            self.assertEqual(people.profile(link), want, link)
        for bad in ('https://www.linkedin.com/feed/', 'https://x.com/home', 'https://www.instagram.com/p/Abc/', 'hello',
                    'https://www.linkedin.com.evil.example/', 'javascript:alert(1)', 'https://medium.com/some-story'):
            if 'evil' in bad:
                self.assertEqual(people.profile(bad)[0], 'site')      # some other site, never LinkedIn
                continue
            with self.assertRaises(ValueError, msg=bad):
                people.profile(bad)

    def test_a_link_alone_is_enough_and_the_name_comes_later(self):
        link = 'https://www.linkedin.com/in/ada/'
        out = people.follow_person(link, d=self.d)
        self.assertIn('recent-activity/all/', out)
        self.assertIn('call follow_person again', out)
        out = people.follow_person('Ada Example', link, d=self.d)
        self.assertIn('1 LinkedIn', out)                 # the save they already had counts
        people.follow_person(profile_link='https://x.com/ada_x', name='Ada Example', d=self.d)
        found = people.people(self.d)
        self.assertEqual(len(found), 1)
        self.assertEqual((found[0]['name'], found[0]['linkedin'], found[0]['x']), ('Ada Example', 'in/ada', 'ada_x'))
        self.assertIn('Removed', people.follow_person(profile_link=link, remove=True, d=self.d))

    def test_a_second_profile_joins_the_same_person(self):
        people.follow_person('Ada Example', 'https://x.com/ada_x', d=self.d)
        people.follow_person('https://www.linkedin.com/company/ada-labs/', d=self.d)          # the link first
        out = people.follow_person('Ada Example', 'https://www.linkedin.com/company/ada-labs/', d=self.d)
        found = people.people(self.d)
        self.assertEqual([p['name'] for p in found], ['Ada Example'])
        self.assertEqual((found[0]['x'], found[0]['linkedin']), ('ada_x', 'company/ada-labs'))
        self.assertNotIn('call follow_person again', out)
        self.assertIn('Saved 1 new', people.save_post(posts=[{'text': 'Ship it.'}], author='ada-labs', d=self.d))
        people.follow_person('https://x.com/other_ada', d=self.d)      # the same name, another account on the same site
        people.follow_person('Ada Example', 'https://x.com/other_ada', d=self.d)
        self.assertEqual(len(people.people(self.d)), 2)

    def test_blogs_on_their_own_domain(self):
        people.follow_person('Ada Example', 'https://medium.com/@ada', d=self.d)
        people.follow_person('Ada Example', 'https://ada.substack.com', d=self.d)
        found = people.people(self.d)
        self.assertEqual(people._place(found, 'https://adablog.example/evals-first-3c697eeed4e4?x=1', 'Ada Example', 't')[::2],
                         ('Medium', 'https://adablog.example/evals-first-3c697eeed4e4'))
        self.assertEqual(people._place(found, 'https://news.ada.example/p/evals', 'Ada Example', 't')[0], 'Substack')
        for url, who in (('https://other.substack.com/p/evals', 'Ada Example'), ('https://news.ada.example/p/evals', ''),
                         ('https://medium.com/@other/evals-3c697eeed4e4', 'Ada Example')):
            with self.assertRaises(ValueError):
                people._place(found, url, who, 't')

    def test_many_linkedin_posts_at_once_without_links(self):
        from datetime import date, timedelta
        people.follow_person('Ada Example', 'https://www.linkedin.com/in/ada', d=self.d)
        posts = [{'text': f'Lesson {n}: write the eval before the prompt, then measure it again.\n… more', 'published': '2d •'}
                 for n in range(3)]
        self.assertIn('Saved 3 new', people.save_post(posts=posts, author='Ada Example', d=self.d))
        self.assertIn('Saved 0 new', people.save_post(posts=posts, author='Ada Example', d=self.d))
        again = {'text': posts[0]['text'], 'url': 'https://www.linkedin.com/p/dz_Ab1'}     # now with its own link
        self.assertIn('Saved 0 new', people.save_post(posts=[again], author='ada', d=self.d))
        recs = [r for r in json.load(open(os.path.join(self.d, 'linkedin.json'), encoding='utf-8')) if 'Lesson' in r['title']]
        self.assertEqual(recs[0]['published'], (date.today() - timedelta(days=2)).isoformat())
        self.assertNotIn('more', recs[0]['title'])
        from keys import norm
        self.assertEqual(len({norm(r['url'], 'LinkedIn') for r in recs}), 3)
        import schema
        pr = schema.Problems()
        schema.check_platform('LinkedIn', recs, pr)      # the check every later import makes
        self.assertEqual(pr.errors, [])

    def test_linkedin_links_in_every_form(self):
        people.follow_person('Ada Example', 'https://www.linkedin.com/in/ada', d=self.d)
        urn = 'https://www.linkedin.com/feed/update/urn:li:activity:7400000000000000001'
        for n, (url, want) in enumerate((
                ('https://www.linkedin.com/posts/ada_evals-activity-7400000000000000001-AbCd?utm=1', urn),
                (urn + '/', urn), ('https://www.linkedin.com/p/dz_WX?x=1', 'https://www.linkedin.com/p/dz_WX'),
                ('https://www.linkedin.com/safety/go/?url=https%3A%2F%2Fwww.linkedin.com%2Fp%2FQq1', 'https://www.linkedin.com/p/Qq1'))):
            self.assertEqual(people._place(people.people(self.d), url, 'Ada Example', f'text {n}')[2], want)
        for url, who in (('https://www.linkedin.com/posts/other_x-activity-7400000000000000009-Ab', ''),
                         ('https://www.linkedin.com/p/abc', 'Stranger'), ('', ''), ('https://evil.example/p/1', 'Ada Example')):
            with self.assertRaises(ValueError):
                people._place(people.people(self.d), url, who, 'text')

    def test_articles_and_partly_bad_batches(self):
        people.follow_person('Ada Example', 'https://ada.substack.com', d=self.d)
        people.follow_person('Ada Example', 'https://medium.com/@ada', d=self.d)
        out = people.save_post(posts=[
            {'url': 'https://ada.substack.com/p/evals?r=1', 'text': 'A long article about giraffes and evals.', 'published': '2026-12-01'},
            {'url': 'https://medium.com/@ada/loops-0123456789ab', 'text': 'A story about giraffes.'},
            {'url': 'https://medium.com/@other/loops-0123456789ac', 'text': 'Not theirs.'}, {'text': ''}], d=self.d)
        self.assertIn('Saved 2 new', out)
        self.assertIn('Not kept: 2', out)
        found = api.find_passages('giraffes', person='Ada Example')
        self.assertIn('https://ada.substack.com/p/evals', found)
        self.assertIn('https://medium.com/@ada/loops-0123456789ab', found)

    def test_a_summary_is_never_shown_as_their_words(self):
        people.follow_person('Ada Example', 'https://www.linkedin.com/in/ada', d=self.d)
        people.save_post(posts=[{'text': 'She argues that giraffe-sized prompts fail.', 'published': '2026-12-01', 'summary': True}],
                         author='Ada Example', d=self.d)
        self.assertIn('a summary, not their words', api.find_passages('giraffe'))
        self.assertIn('not the author', api.read_save(api.search_saves('giraffe').split('[')[1].split(']')[0]))
        out = people.follow_person('Ada Example', d=self.d)      # the next round knows where this one stopped
        self.assertIn('LinkedIn 1 (2026-12-01 to 2026-12-01)', out)

    def test_dates_as_sites_show_them(self):
        from datetime import date, timedelta
        ago = lambda n: (date.today() - timedelta(days=n)).isoformat()
        for shown, want in (('11h', ago(0)), ('2d •', ago(2)), ('3w', ago(21)), ('4mo', ago(120)), ('1yr', ago(365)),
                            ('now', ago(0)), ('2026-11-30', '2026-11-30'), ('', '')):
            self.assertEqual(people.posted(shown), want, shown)
        with self.assertRaises(ValueError):
            people.posted('yesterday-ish')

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
