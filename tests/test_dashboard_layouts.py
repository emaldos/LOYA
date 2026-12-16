import json,os,unittest
from _isolate import IsolatedData
from Cores.Services import dashboard_service as dash
from Cores.Services import dashboard_layouts as layouts
def _cards(*widgets):return [{"id":widget,"widget":widget,"size":"1x1"} for widget in widgets]
class DashboardLayoutsTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData()
        self.dir=self.iso.start()
        self.shipped=dash.SHIPPED_LAYOUTS
    def tearDown(self):
        dash.SHIPPED_LAYOUTS=self.shipped
        self.iso.stop()
    def _settings(self,data=None):
        path=os.path.join(self.dir,"settings.json")
        if data is not None:
            with open(path,"w",encoding="utf-8") as handle:json.dump(data,handle)
        if not os.path.exists(path):return {}
        with open(path,encoding="utf-8") as handle:return json.load(handle)
    def _keys(self):return [layout["key"] for layout in layouts.listing()["layouts"]]
    def _ship(self,*entries):
        dash.SHIPPED_LAYOUTS=[{"id":layout_id,"version":version,"name":layout_id.title(),"description":"","cards":_cards(*widgets)} for layout_id,version,widgets in entries]
    def test_the_data_file_ships_valid_layouts(self):
        ids=[layout["id"] for layout in dash.load_shipped_layouts()]
        self.assertEqual(["overview","pentest_day","monitoring","osint","reporting"],ids)
        catalog={widget["id"] for widget in dash.WIDGET_CATALOG}
        with open(dash.DEFAULTS_PATH,encoding="utf-8") as handle:raw=json.load(handle)
        for stored,loaded in zip(raw["layouts"],dash.load_shipped_layouts()):
            self.assertEqual(len(stored["cards"]),len(loaded["cards"]),stored["id"])
            self.assertGreaterEqual(loaded["version"],1)
            self.assertEqual(len(loaded["cards"]),len({card["id"] for card in loaded["cards"]}))
            for card in loaded["cards"]:
                self.assertIn(card["widget"],catalog)
                self.assertIn(card["size"],dash.SIZE_PRESETS)
        self.assertIs(dash.DEFAULT_LAYOUT,dash.SHIPPED_LAYOUTS[0]["cards"])
    def test_a_broken_data_file_falls_back(self):
        path=os.path.join(self.dir,"broken.json")
        with open(path,"w",encoding="utf-8") as handle:handle.write("{not json")
        self.assertEqual([],dash.load_shipped_layouts(path))
        with open(path,"w",encoding="utf-8") as handle:json.dump({"layouts":[{"id":"Bad Id","cards":[{"widget":"notes_count","size":"1x1"}]},{"id":"ok","cards":[{"widget":"nope","size":"1x1"},{"widget":"notes_count","size":"9x9"},{"widget":"notes_count","size":"1x1","look":{"accent":"<b>","effects":["glow","x"]}}]}]},handle)
        self.assertEqual([{"id":"ok","version":1,"name":"ok","description":"","cards":[{"id":"notes_count","widget":"notes_count","size":"1x1","look":{"effects":["glow"]}}]}],dash.load_shipped_layouts(path))
    def test_a_fresh_install_starts_on_overview_with_no_banner(self):
        found=layouts.listing()
        self.assertEqual("default:overview",found["active"])
        self.assertEqual([],found["new"])
        self.assertEqual([],dash.get_stats()["new_layouts"])
        self.assertEqual(dash.DEFAULT_LAYOUT,dash.get_layout())
        self.assertEqual({},self._settings())
    def test_an_upgrade_keeps_the_saved_dashboard_and_offers_the_defaults_once(self):
        mine=[{"id":"x","widget":"notes_by_group","size":"1x2"},{"id":"y","widget":"notes_count","size":"1x1"}]
        self._settings({"dashboard":{"cards":mine},"dashboard_layouts":{"Old":_cards("targets_count")}})
        self.assertEqual(mine,dash.get_layout())
        found=layouts.listing()
        self.assertEqual("",found["active"])
        self.assertTrue(found["custom"])
        self.assertEqual(["overview","pentest_day","monitoring","osint","reporting"],[item["id"] for item in found["new"]])
        self.assertEqual(found["new"],dash.get_stats()["new_layouts"])
        self.assertEqual(mine,self._settings()["dashboard"]["cards"])
        self.assertNotIn("dashboard_defaults",self._settings())
        self.assertEqual([],layouts.dismiss_new()["new"])
        self.assertEqual([],dash.get_stats()["new_layouts"])
        self.assertEqual(mine,dash.get_layout())
        result=layouts.apply("default:monitoring")
        self.assertEqual("My dashboard",result["kept"])
        self.assertEqual(mine,self._settings()["dashboard_layouts"]["My dashboard"])
        self.assertEqual("default:monitoring",result["active"])
        self.assertEqual(mine,layouts.apply("user:My dashboard")["cards"])
        self.assertEqual("",layouts.apply("default:monitoring")["kept"])
    def test_an_upgrade_on_the_old_default_is_seen_as_overview(self):
        self._settings({"dashboard":{"cards":[dict(card) for card in dash.DEFAULT_LAYOUT]}})
        self.assertEqual("default:overview",layouts.listing()["active"])
        self.assertEqual("",layouts.apply("default:osint")["kept"])
        self.assertNotIn("dashboard_layouts",self._settings())
    def test_editing_a_default_is_remembered_and_an_update_does_not_overwrite_it(self):
        self._ship(("overview",1,("notes_count","targets_count")),("pentest_day",1,("live_target",)))
        layouts.apply("default:pentest_day")
        edited=_cards("live_target","recent_jobs")
        dash.save_layout(edited)
        found={layout["key"]:layout for layout in layouts.listing()["layouts"]}
        self.assertTrue(found["default:pentest_day"]["edited"])
        self.assertFalse(found["default:overview"]["edited"])
        self._ship(("overview",2,("notes_count",)),("pentest_day",2,("live_target","tools_launch","reports")))
        found={layout["key"]:layout for layout in layouts.listing()["layouts"]}
        self.assertEqual(["live_target","recent_jobs"],[card["widget"] for card in found["default:pentest_day"]["cards"]])
        self.assertTrue(found["default:pentest_day"]["update"])
        self.assertEqual(["notes_count"],[card["widget"] for card in found["default:overview"]["cards"]])
        self.assertEqual(edited,dash.get_layout())
        self.assertEqual(edited,layouts.apply("default:pentest_day")["cards"])
        result=layouts.reset("default:pentest_day")
        self.assertEqual(["live_target","tools_launch","reports"],[card["widget"] for card in result["cards"]])
        self.assertFalse(next(layout for layout in result["listing"]["layouts"] if layout["key"]=="default:pentest_day")["edited"])
    def test_saving_the_shipped_cards_again_clears_the_edited_mark(self):
        self._ship(("overview",1,("notes_count","targets_count")))
        dash.save_layout(_cards("notes_count"))
        self.assertEqual(1,layouts.listing()["edited"])
        dash.save_layout(_cards("notes_count","targets_count"))
        self.assertEqual(0,layouts.listing()["edited"])
        self.assertEqual({},self._settings()["dashboard_defaults"]["edited"])
    def test_a_deleted_default_never_comes_back_with_an_update(self):
        self._ship(("overview",1,("notes_count",)),("monitoring",1,("monitor_changes",)))
        layouts.delete("default:monitoring")
        self.assertEqual(["default:overview"],self._keys())
        self._ship(("overview",1,("notes_count",)),("monitoring",3,("monitor_changes","schedules")),("extra",1,("reports",)))
        self.assertEqual(["default:overview","default:extra"],self._keys())
        found=layouts.listing()
        self.assertEqual(["monitoring"],[item["id"] for item in found["deleted"]])
        self.assertEqual(["extra"],[item["id"] for item in found["new"]])
        with self.assertRaises(ValueError):layouts.apply("default:monitoring")
        layouts.dismiss_new()
        self.assertEqual([],layouts.listing()["new"])
        self.assertEqual(["default:overview","default:monitoring","default:extra"],[layout["key"] for layout in layouts.restore("monitoring")["listing"]["layouts"]])
        self.assertEqual(["monitor_changes","schedules"],[card["widget"] for card in layouts.apply("default:monitoring")["cards"]])
    def test_deleting_the_active_layout_keeps_the_cards_and_does_not_save_them_again(self):
        self._ship(("overview",1,("notes_count",)),("monitoring",1,("monitor_changes",)))
        layouts.apply("default:monitoring")
        result=layouts.delete("default:monitoring")
        self.assertEqual("",result["active"])
        self.assertEqual(["monitor_changes"],[card["widget"] for card in result["cards"]])
        self.assertEqual("",layouts.apply("default:overview")["kept"])
        self.assertNotIn("dashboard_layouts",self._settings())
    def test_rename_default_and_user_layouts(self):
        self._ship(("overview",1,("notes_count",)))
        result=layouts.rename("default:overview","Home")
        self.assertEqual("Home",result["listing"]["layouts"][0]["name"])
        self.assertTrue(result["listing"]["layouts"][0]["edited"])
        self.assertEqual("default:overview",result["active"])
        self.assertFalse(layouts.rename("default:overview","Overview")["listing"]["layouts"][0]["edited"])
        layouts.save_as("  Night   shift ")
        self.assertEqual("user:Night shift",layouts.listing()["active"])
        layouts.save_as("Other")
        with self.assertRaises(ValueError):layouts.rename("user:Other","night SHIFT")
        with self.assertRaises(ValueError):layouts.rename("user:Other","   ")
        result=layouts.rename("user:Other","Day")
        self.assertEqual("user:Day",result["active"])
        self.assertEqual(["Day","Night shift"],dash.list_layouts())
    def test_edits_follow_the_active_user_layout(self):
        self._ship(("overview",1,("notes_count",)))
        layouts.save_as("Mine")
        dash.save_layout(_cards("reports","loot_counts"))
        self.assertEqual(["reports","loot_counts"],[card["widget"] for card in self._settings()["dashboard_layouts"]["Mine"]])
        self.assertEqual(0,layouts.listing()["edited"])
        layouts.apply("default:overview")
        self.assertEqual(["reports","loot_counts"],[card["widget"] for card in layouts.apply("user:Mine")["cards"]])
    def test_reset_all_restores_every_default_and_keeps_user_layouts(self):
        self._ship(("overview",1,("notes_count",)),("monitoring",1,("monitor_changes",)),("osint",1,("osint_summary",)))
        dash.save_layout(_cards("reports"))
        layouts.rename("default:osint","Recon")
        layouts.delete("default:monitoring")
        layouts.save_as("Mine")
        result=layouts.reset_all()
        self.assertEqual(["default:overview","default:monitoring","default:osint","user:Mine"],[layout["key"] for layout in result["listing"]["layouts"]])
        self.assertEqual([False,False,False,False],[layout["edited"] for layout in result["listing"]["layouts"]])
        self.assertEqual("Osint",result["listing"]["layouts"][2]["name"])
        self.assertEqual("user:Mine",result["active"])
        self.assertEqual(["reports"],[card["widget"] for card in result["cards"]])
        layouts.apply("default:overview")
        dash.save_layout(_cards("reports"))
        self.assertEqual(["notes_count"],[card["widget"] for card in layouts.reset_all()["cards"]])
        with self.assertRaises(ValueError):layouts.reset("user:Mine")
    def test_card_looks_are_cleaned_and_kept(self):
        saved=dash.save_layout([{"id":"a","widget":"notes_count","size":"0.75x2","look":{"accent":"violet","style":"solid","icon":"shield","effects":["tilt","countup","bogus"],"extra":"x"}},{"id":"b","widget":"reports","size":"1x3","look":{"accent":"javascript:alert(1)","style":"<img>","icon":"../x","effects":"glow"}}])
        self.assertEqual({"accent":"violet","style":"solid","icon":"shield","effects":["countup","tilt"]},saved[0]["look"])
        self.assertNotIn("look",saved[1])
        self.assertEqual(saved,dash.get_layout())
        with self.assertRaises(ValueError):dash.save_layout([{"id":"a","widget":"notes_count","size":"3x3"}])
    def test_an_emptied_layout_stays_empty(self):
        dash.save_layout([])
        self.assertEqual([],dash.get_layout())
        self.assertEqual("default:overview",layouts.listing()["active"])
        self.assertEqual(dash.DEFAULT_LAYOUT,layouts.reset("default:overview")["cards"])
    def test_old_calls_still_work(self):
        self._settings({"dashboard_layouts":{"Mine":_cards("notes_count")}})
        self.assertEqual(dash.CLASSIC_LAYOUT,dash.apply_preset("classic"))
        self.assertEqual("",layouts.listing()["active"])
        self.assertEqual(["notes_count"],[card["widget"] for card in dash.apply_layout("Mine")])
        self.assertEqual(["Classic","Mine"],sorted(dash.list_layouts()+["Classic"]))
        self.assertEqual([],dash.delete_layout("Mine"))
        self.assertEqual([],dash.delete_layout("Mine"))
if __name__=="__main__":unittest.main()
