import unittest
import _isolate
from Cores.Services.scope import windows
WEEK=["mon","tue","wed","thu","fri"]
class RangeWordTests(unittest.TestCase):
    def parsed(self,text):
        window,errors,warnings=windows.parse_text(text)
        self.assertEqual(([],[]),(errors,warnings),text)
        return window["days"],window["start_time"],window["end_time"],window["tz"]
    def test_to_is_a_range_word_for_days_and_times(self):
        self.assertEqual((WEEK,"09:00","18:00","local"),self.parsed("Mon to Fri 09:00 to 18:00"))
    def test_until_dash_and_filler_words(self):
        self.assertEqual((WEEK,"09:00","17:30","+00:00"),self.parsed("Monday until Friday from 9:00 until 17:30 utc"))
        self.assertEqual((WEEK,"09:00","18:00","local"),self.parsed("mon - fri 09:00 - 18:00"))
        self.assertEqual((["sat","sun"],"22:00","24:00","local"),self.parsed("sat to sun between 22:00 and 24:00"))
        self.assertEqual((WEEK,"09:00","18:00","local"),self.parsed("mon \u2013 fri 09:00\u201318:00"))
    def test_the_compact_form_still_parses_the_same(self):
        self.assertEqual((WEEK,"09:00","18:00","+02:00"),self.parsed("mon-fri 09:00-18:00 +02:00"))
        self.assertEqual((["fri"],"22:00","06:00","+01:00"),self.parsed("fri 22:00-06:00 +01:00"))
    def test_a_range_word_is_never_taken_for_a_time_zone(self):
        for text in ("Mon to Fri 09:00 to 18:00","mon to","to fri 09:00-18:00","mon until 09:00-18:00"):
            _window,errors,warnings=windows.parse_text(text)
            self.assertEqual([],[message for message in errors+warnings if "Time zone" in message],text)
    def test_each_problem_is_reported_once(self):
        window,errors,warnings=windows.parse_text("to fri 09:00 10:00 11:00")
        self.assertIsNone(window)
        self.assertEqual([windows.RANGE_HINT,windows.TIME_HINT],errors)
        self.assertEqual([],warnings)
        window,errors,_warnings=windows.parse_text("mon to fri 25:00 to 26:00")
        self.assertEqual((None,[windows.TIME_HINT]),(window,errors))
    def test_a_range_of_mixed_kinds_is_one_clear_error(self):
        window,errors,_warnings=windows.parse_text("mon to 09:00-18:00")
        self.assertEqual((None,[windows.RANGE_HINT]),(window,errors))
    def test_an_unknown_zone_still_warns_once_and_uses_local_time(self):
        window,errors,warnings=windows.parse_text("mon to fri 09:00 to 18:00 Europe/Berlin")
        self.assertEqual(([],1,"local"),(errors,len(warnings),window["tz"]))
        self.assertIn("Europe/Berlin",warnings[0])
if __name__=="__main__":unittest.main()
