import os,sys,unittest
from datetime import datetime,timedelta,timezone
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import _isolate
from Cores.Services.scope import windows
PLUS_ONE=timezone(timedelta(hours=1))
def at(day,hour,minute=0,tz=PLUS_ONE):return datetime(2026,12,day,hour,minute,tzinfo=tz)
class Parsing(unittest.TestCase):
    def test_days_hours_and_offset(self):
        window,errors,warnings=windows.parse_text("mon-fri 09:00-18:00 +01:00")
        self.assertEqual(([],[]),(errors,warnings))
        self.assertEqual({"days":["mon","tue","wed","thu","fri"],"start_time":"09:00","end_time":"18:00","tz":"+01:00"},{key:window[key] for key in ("days","start_time","end_time","tz")})
    def test_day_lists_groups_and_wrapping_ranges(self):
        self.assertEqual(["sat","sun"],windows.parse_days("weekends")[0])
        self.assertEqual(["mon","wed"],windows.parse_days("wed,mon")[0])
        self.assertEqual(["mon","fri","sat","sun"],windows.parse_days("fri-mon")[0])
        self.assertFalse(windows.parse_days("someday")[1])
    def test_an_iana_name_falls_back_to_local_time_with_a_warning(self):
        window,errors,warnings=windows.parse_text("sat 10:00-12:00 Europe/Berlin")
        self.assertEqual([],errors)
        self.assertEqual("local",window["tz"])
        self.assertIn("Europe/Berlin",warnings[0])
    def test_bad_times_are_errors(self):
        self.assertIsNone(windows.parse_text("mon 25:00-26:00")[0])
        self.assertTrue(windows.normalize({"start_time":"9am"})[1])
    def test_text_round_trip(self):
        window=windows.parse_text("mon-fri 09:00-18:00 -05:00")[0]
        self.assertEqual("mon,tue,wed,thu,fri 09:00-18:00 -05:00",windows.text_of(window))
class Matching(unittest.TestCase):
    def setUp(self):self.office=windows.parse_text("mon-fri 09:00-18:00 +01:00")[0]
    def test_inside_and_outside_office_hours(self):
        self.assertTrue(windows.in_window(self.office,at(2,9,30)))
        self.assertFalse(windows.in_window(self.office,at(2,18,0)))
        self.assertFalse(windows.in_window(self.office,at(5,10)))
    def test_the_offset_converts_the_run_time(self):
        self.assertTrue(windows.in_window(self.office,datetime(2026,12,2,8,30,tzinfo=timezone.utc)))
        self.assertFalse(windows.in_window(self.office,datetime(2026,12,2,7,30,tzinfo=timezone.utc)))
    def test_overnight_window_belongs_to_its_start_day(self):
        night=windows.parse_text("fri 22:00-06:00 +01:00")[0]
        self.assertTrue(windows.in_window(night,at(4,23)))
        self.assertTrue(windows.in_window(night,at(5,5,59)))
        self.assertFalse(windows.in_window(night,at(5,6)))
        self.assertFalse(windows.in_window(night,at(3,23)))
    def test_valid_from_and_to(self):
        window=windows.normalize({"days":"daily","tz":"+00:00","valid_from":"2026-12-03","valid_to":"2026-12-04"})[0]
        self.assertFalse(windows.in_window(window,datetime(2026,12,2,12,tzinfo=timezone.utc)))
        self.assertTrue(windows.in_window(window,datetime(2026,12,4,12,tzinfo=timezone.utc)))
    def test_check_combines_windows_and_dates(self):
        self.assertTrue(windows.check([],[],at(2,3))["ok"])
        self.assertFalse(windows.check([self.office],[],at(2,3))["ok"])
        outside=windows.check([],[("2030-01-01","2030-02-01","project Acme")],at(2,12))
        self.assertFalse(outside["ok"])
        self.assertIn("project Acme",outside["message"])
        self.assertTrue(windows.check([],[("2020-01-01","","project Acme")],at(2,12))["ok"])
if __name__=="__main__":unittest.main()
