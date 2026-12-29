import json
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import guetteur as ed  # noqa: E402

ed.TZ = ed.ZoneInfo('Europe/Paris')

ICS = """BEGIN:VCALENDAR\r
BEGIN:VEVENT\r
SUMMARY:Analyse : primitives\\, intégrales et suites (EVAL)\r
DESCRIPTION:Matière: Analyse : primitives\\, intégrales et suites\\nType: Examen\r
DTSTART:20261214T070000Z\r
DTEND:20261218T170000Z\r
END:VEVENT\r
BEGIN:VEVENT\r
SUMMARY:Test à distance APIS\r
DTSTART;VALUE=DATE:20261207\r
DTEND;VALUE=DATE:20261208\r
END:VEVENT\r
BEGIN:VEVENT\r
SUMMARY:Cours magistral\r
DTSTART:20261210T080000\r
END:VEVENT\r
BEGIN:VEVENT\r
SUMMARY:Dénombrement et probabilités (EVAL)\r
 \r
DTSTART:20250101T080000\r
END:VEVENT\r
END:VCALENDAR\r
"""


class ExamDates(unittest.TestCase):
    def setUp(self):
        self.syllabus = json.loads((Path(__file__).resolve().parent.parent / 'examples' / 'ecues.json').read_text(encoding='utf-8'))

    def test_parse_and_filter(self):
        evs = ed.candidates(ed.parse_ics(ICS), 'Auriga', self.syllabus, date(2026, 9, 1))
        self.assertEqual(len(evs), 2)  # course and old event left out
        apis = evs[0]
        self.assertEqual((apis['debut'], apis['fin'], apis['type']), ('2026-12-14', '2026-12-18', 'Examen'))
        self.assertEqual(apis['titre'], 'Analyse : primitives, intégrales et suites')
        self.assertEqual(apis['ecue'], 'maths/S1/APIS')
        self.assertEqual((evs[1]['debut'], evs[1]['type']), ('2026-12-07', 'Test à distance'))
        self.assertNotIn('fin', evs[1])  # all-day DTEND is exclusive

    def test_merge_skips_known_dates(self):
        evs = ed.candidates(ed.parse_ics(ICS), 'Auriga', self.syllabus, date(2026, 9, 1))
        known = [{'debut': '2026-12-14', 'titre': 'Analyse : primitives, intégrales et suites', 'type': 'Examen'}]
        self.assertNotIn('2026-12-14', [n['debut'] for n in ed.merge(known, evs)])  # already listed
        self.assertEqual(ed.merge([], evs + evs), sorted(evs, key=lambda e: e['debut']))  # sorted by date
        known = [{'debut': '2026-12-07', 'titre': 'Autre titre', 'type': 'Test à distance'}]
        self.assertNotIn('2026-12-07', [n['debut'] for n in ed.merge(known, evs)])  # same day, same type

    def test_moodle_open_close_pairs_and_course_codes(self):
        ics = ('BEGIN:VCALENDAR\r\n'
               'BEGIN:VEVENT\r\nSUMMARY:MATHS APIS : TEST 1 FR 16 novembre s’ouvre\r\nCATEGORIES:S1-MATHS-2031\r\nDTSTART:20261116T060000Z\r\nEND:VEVENT\r\n'
               'BEGIN:VEVENT\r\nSUMMARY:MATHS APIS : TEST 1 FR 16 novembre se termine\r\nCATEGORIES:S1-MATHS-2031\r\nDTSTART:20261116T120000Z\r\nEND:VEVENT\r\n'
               'BEGIN:VEVENT\r\nSUMMARY:QCM2 s’ouvre\r\nCATEGORIES:2627_I_INF_FISE_S01_CN_PC_MECA_1\r\nDTSTART:20261123T230000Z\r\nEND:VEVENT\r\n'
               'BEGIN:VEVENT\r\nSUMMARY:QCM2 se termine\r\nCATEGORIES:2627_I_INF_FISE_S01_CN_PC_MECA_1\r\nDTSTART:20261124T225900Z\r\nEND:VEVENT\r\n'
               'END:VCALENDAR\r\n')
        evs = ed.candidates(ed.parse_ics(ics), 'Moodle', self.syllabus, date(2026, 9, 1))
        self.assertEqual([(e['titre'], e['debut'], e.get('fin'), e['ecue']) for e in evs], [
            ('MATHS APIS : TEST 1 FR 16 novembre', '2026-11-16', None, 'maths/S1/APIS'),
            ('QCM2', '2026-11-24', None, 'physique/S1/Mécanique')])  # 00:00-23:59 Paris time: one day

    def test_mail_event(self):
        sent = date(2026, 10, 19)
        ev = ed.mail_event('[EPITA]  Ouverture le\xa0lundi 5 octobre 2026, 07:00 : Test 1  FR : ECUE DP', '', date(2026, 10, 3))
        self.assertEqual((ev['summary'], ev['start']), ('Test 1 FR : ECUE DP', date(2026, 10, 5)))
        body = ('Annonces -> X par Jean Dupont, lundi 19 octobre 2026, 12:51 ' + '-' * 30 +
                ' Bonjour à tous, Ci-joint le PLANNING pour les EXAMENS DU B1 qui auront lieu LA SEMAINE DU 26/10. Merci.')
        ev = ed.mail_event('[EPITA]  Scolarité Prépa Lyon : [EXAMENS B1 _ 2627]', body, sent)
        self.assertEqual((ev['start'], ev['end'], ev['categories']), (date(2026, 10, 26), date(2026, 10, 30), 'Scolarité Prépa Lyon'))
        ev = ed.mail_event('[EPITA]  S1-MATHS-2031 : TEST 1 lundi 5 octobre', 'rien', date(2026, 9, 28))
        self.assertEqual(ev['start'], date(2026, 10, 5))
        self.assertIsNone(ed.mail_event('[EPITA]  Cours : Partiel physique', 'par X, lundi 19 octobre 2026 ' + '-' * 30 + ' Les notions à revoir.', sent))
        self.assertIsNone(ed.mail_event('[QCM_SUP_15.09.26]', 'Veuillez trouver vos notes sur 20 du QCM du 15/09/2026', date(2026, 9, 15)))
        self.assertIsNone(ed.mail_event('RE: [EPITA] Test 1 lundi 5 octobre', '', sent))

    def test_cli_merge(self):
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / 'cal.json'
            with mock.patch.object(ed, 'fetch_ics', return_value=ICS), mock.patch('sys.stdout'), mock.patch('sys.stderr'):
                ed.main(['--ics', 'https://planning.example/x.ics', '--merge', str(out), '--since', '2026-09-01'])
                ed.main(['--ics', 'https://planning.example/x.ics', '--merge', str(out), '--since', '2026-09-01'])
            items = json.loads(out.read_text(encoding='utf-8'))
            self.assertEqual([i['debut'] for i in items], ['2026-12-07', '2026-12-14'])  # second run adds nothing
            self.assertEqual(items[0]['source'], 'planning.example')


class English(unittest.TestCase):
    def test_sample_calendar(self):
        text = (Path(__file__).resolve().parent.parent / 'examples/school.ics').read_text(encoding='utf-8')
        found = ed.candidates(ed.parse_ics(text), 'ics', {}, ed.date(2027, 1, 1))
        self.assertEqual([(f['titre'], f['type']) for f in found],
                         [('Quiz 3: Limits', 'Test à distance'), ('Midterm: Electronics', 'Examen'),
                          ('Partiel de physique', 'Examen'), ('Klausur Informatik', 'Examen')])

    def test_moodle_in_english(self):
        ics = ('BEGIN:VCALENDAR\nBEGIN:VEVENT\nSUMMARY:Quiz 3 opens\nDTSTART:20270110T080000Z\nEND:VEVENT\n'
               'BEGIN:VEVENT\nSUMMARY:Quiz 3 closes\nDTSTART:20270112T080000Z\nEND:VEVENT\n'
               'BEGIN:VEVENT\nSUMMARY:Lecture\nDTSTART:20270112T080000Z\nEND:VEVENT\nEND:VCALENDAR')
        [found] = ed.candidates(ed.parse_ics(ics), 'moodle.example.edu', {}, ed.date(2026, 9, 1))
        self.assertEqual((found['titre'], found['debut'], found['fin']), ('Quiz 3', '2027-01-10', '2027-01-12'))


if __name__ == '__main__':
    unittest.main()
