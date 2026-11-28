import time,unittest
import _isolate
from Cores import html_guard
from Cores.Services import reports_service
from Cores.Services import report_export
from Cores.Services.ai_futures.converters import markup
class MarkupDeclarationGuardTests(unittest.TestCase):
    def test_normal_documents_pass_through_unchanged(self):
        for document in ("","<p>plain</p>","<!DOCTYPE html><p>a</p><!-- note -->",'<a title="x<!--y-->">link</a>',"<p>"+"<!-- c -->"*50+"</p>"):
            self.assertEqual(document,html_guard.defuse_markup_declarations(document))
    def test_unterminated_comments_and_declarations_are_removed(self):
        self.assertEqual("<p>a</p>",html_guard.defuse_markup_declarations("<p>a</p><!-- never closed"))
        self.assertEqual("<p>a</p>",html_guard.defuse_markup_declarations("<p>a</p><!DOCTYPE never closed"))
    def test_many_declarations_are_removed_and_the_text_kept(self):
        self.assertEqual("x"*2000,html_guard.defuse_markup_declarations("<!-- c -->x"*2000))
    def test_hostile_markup_is_defused_in_linear_time(self):
        started=time.monotonic()
        self.assertEqual("",html_guard.defuse_markup_declarations("<!--"*250000))
        self.assertEqual("",html_guard.defuse_markup_declarations("<!"+"-"*1000000))
        self.assertEqual("",html_guard.defuse_markup_declarations("<!a"*250000))
        self.assertLess(time.monotonic()-started,5)
    def test_every_parser_entry_point_stays_fast(self):
        started=time.monotonic()
        for payload in ("<!--"*250000,"<!"+"-"*1000000):
            reports_service.sanitize_html(payload)
            reports_service._dom(payload)
            report_export.parse_rich(payload)
            markup.html_to_markdown(payload)
        self.assertLess(time.monotonic()-started,20)
    def test_the_sanitizer_output_is_unchanged_for_comments(self):
        self.assertEqual(reports_service.sanitize_html("<p>a<!-- x -->b</p>"),reports_service.sanitize_html("<p>ab</p>"))
if __name__=="__main__":unittest.main()
