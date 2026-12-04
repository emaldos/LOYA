import unittest
import _isolate
from Cores.Bridge import mini_terminal_api as bridge
from Cores.Services import terminal_service as svc
KEY="jhere01"
def epilogue():return bridge._epilogues(KEY)[0]
def short():return svc.pwsh_short_epilogue(KEY)
class PowerShellHereStringFromMiniTests(unittest.TestCase):
    def steps(self,lines,ending):
        sent=[]
        command=""
        for line in lines:
            command=line if not command else command+"\n"+line
            still_open=bridge._powershell_open(command)
            sent.append((command,line+("" if still_open else epilogue())+ending))
        return sent
    def test_a_here_string_typed_line_by_line_is_accepted(self):
        for ending in ("\r\n","\r"):
            for command,line in self.steps(["$text=@'","first line","second 'quoted' line","'@","Write-Output $text"][:4],ending):
                self.assertTrue(bridge.line_matches_command(command,line,KEY,"powershell"),(command,line))
    def test_double_quoted_here_string_and_pwsh(self):
        for command,line in self.steps(['$body=@"','value $env:USERNAME','"@'],"\r\n"):
            self.assertTrue(bridge.line_matches_command(command,line,KEY,"pwsh"),(command,line))
    def test_the_short_epilogue_also_closes(self):
        command="$text=@'\nbody\n'@"
        self.assertTrue(bridge.line_matches_command(command,"'@"+short()+"\r\n",KEY,"powershell"))
    def test_a_whole_command_still_works(self):
        self.assertTrue(bridge.line_matches_command("Get-Date","Get-Date"+epilogue()+"\r\n",KEY,"powershell"))
    def test_a_closed_command_without_the_marker_is_refused(self):
        self.assertFalse(bridge.line_matches_command("Get-Date","Get-Date\r\n",KEY,"powershell"))
    def test_text_that_is_not_the_last_line_of_the_command_is_refused(self):
        command="$text=@'\nbody"
        self.assertFalse(bridge.line_matches_command(command,"Remove-Item -Recurse C:\\\r\n",KEY,"powershell"))
        self.assertFalse(bridge.line_matches_command(command,"$text=@'\r\n",KEY,"powershell"))
    def test_two_lines_in_one_write_are_refused(self):
        command="$text=@'\nbody"
        self.assertFalse(bridge.line_matches_command(command,"$text=@'\nbody\r\n",KEY,"powershell"))
    def test_a_marker_is_refused_while_the_here_string_is_open(self):
        command="$text=@'\nbody"
        self.assertFalse(bridge.line_matches_command(command,"body"+epilogue()+"\r\n",KEY,"powershell"))
    def test_a_quoted_at_sign_or_a_comment_does_not_open(self):
        self.assertFalse(bridge._powershell_open("Write-Output \"@'\""))
        self.assertFalse(bridge._powershell_open("# @'"))
        self.assertTrue(bridge._powershell_open("$a = @'"))
        self.assertFalse(bridge._powershell_open("$a = @'\nx\n'@"))
if __name__=="__main__":unittest.main()
