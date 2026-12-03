import os,re,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _teamchat_devices import TeamChatCase
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def read(*parts):
    with open(os.path.join(ROOT,*parts),encoding="utf-8") as handle:return handle.read()
class SettingsTabMarkupTests(unittest.TestCase):
    def test_team_chat_tab_comes_right_after_security(self):
        tabs=re.findall(r'class="set-tab[^"]*" data-tab="([a-z]+)"',read("UI","pages","settings.html"))
        self.assertEqual("teamchat",tabs[tabs.index("security")+1])
        self.assertEqual(1,tabs.count("teamchat"))
    def test_team_chat_panel_exists_and_extensions_only_points_to_it(self):
        html=read("UI","pages","settings.html")
        self.assertIn('<div class="set-panel" data-tab-panel="teamchat"></div>',html)
        extensions=html.split('data-tab-panel="extensions"',1)[1].split('data-tab-panel="ai"',1)[0]
        self.assertIn('data-goto-tab="teamchat"',extensions)
        self.assertNotIn("Pair a device",extensions)
    def test_card_mounts_in_the_team_chat_tab(self):
        source=read("UI","js","components","team-chat-settings.js")
        self.assertIn('registry.register("settings.cards",{id:"teamchat",section:"teamchat"',source)
        self.assertNotIn('section:"extensions"',source)
    def test_dock_button_is_never_hidden_in_the_markup(self):
        main=read("UI","windows","main.html")
        self.assertIn('<button type="button" class="ai-toggle-btn tchat-dock-btn" id="teamChatToggleBtn"',main)
    def test_no_team_chat_text_points_to_extensions_any_more(self):
        for name in ("core","drawer","project-tab","rooms","settings"):
            self.assertNotIn("Settings, Extensions",read("UI","js","components","team-chat-"+name+".js"),name)
class OfflineReadsTests(TeamChatCase):
    encrypted=False
    def test_offline_view_reads_start_nothing(self):
        chat=self.chat()
        info=chat.available()
        self.assertFalse(info["encryption"])
        self.assertEqual("sidebar",chat.settings_get()["view_mode"])
        self.assertFalse(chat.status()["enabled"])
        self.assertFalse(chat.running())
        self.assertFalse(chat.status()["listening"])
        self.assertEqual(0,chat.status()["sessions"])
if __name__=="__main__":unittest.main()
