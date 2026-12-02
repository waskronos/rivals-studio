import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engine"))
from cosmetic_audio import plan_variants, reference_replacements

def table(rows):
    return [{"Type":"DataTable","Properties":{"RowStruct":"Object'/Script/Marvel.MarvelAbilityAudioPack'"},"Rows":rows}]
def event(skin,name):
    return "AkAudioEvent'/Game/Marvel/Wwise/Assets/WwiseEvents/Characters/1033/"+skin+"/ability/sfx_"+skin+"_"+name+".sfx_"+skin+"_"+name+"'"
def row(skin,name,enemy=True):
    return {"Event":event(skin,name),"AudioID":1,"bEnemyHear":enemy,"bFriendlyHear":True,"FadeoutDuration":0.5}

class AudioPlanTests(unittest.TestCase):
    def test_plan_changes_only_the_matching_native_event_reference(self):
        default={"one":row("1033001","left_gun_play")}
        source={"one":row("1033504","left_gun_play")}
        p=plan_variants(table(default),table(source),"1033","1033001","1033504")
        self.assertEqual(len(p["changes"]),1)
        self.assertEqual(p["proposedRows"]["one"]["bEnemyHear"],True)
        self.assertEqual(p["proposedRows"]["one"]["FadeoutDuration"],0.5)
        self.assertEqual(default["one"]["Event"],event("1033001","left_gun_play"))
        self.assertFalse(p["verification"]["playbackVerified"])
    def test_references_are_specific_names_and_variable_lengths_are_refused(self):
        default={"one":row("1033001","left_gun_play")}
        source={"one":row("1033504","left_gun_play")}
        p=plan_variants(table(default),table(source),"1033","1033001","1033504")
        replacements=reference_replacements(p)
        self.assertNotIn("1033001",replacements)
        self.assertIn("sfx_1033001_left_gun_play",replacements)
        p["changes"][0]["to"]=p["changes"][0]["to"].replace("/ability/","/longer_folder/")
        with self.assertRaisesRegex(RuntimeError,"length"):
            reference_replacements(p)
    def test_hearing_changes_protected_cues_and_extra_rows_are_not_copied(self):
        default={"one":row("1033001","left_gun_play"),"hit":row("1033001","left_impact_play")}
        source={"one":row("1033504","left_gun_play",False),"hit":row("1033504","left_impact_play"),"extra":row("1033504","extra")}
        p=plan_variants(table(default),table(source),"1033","1033001","1033504")
        self.assertEqual(p["changes"],[])
        self.assertEqual(p["proposedRows"],default)
        self.assertEqual(p["sourceOnlyRowsExcluded"],["extra"])
        self.assertEqual(p["protectedFieldDifferences"][0]["fields"],["bEnemyHear"])
    def test_schema_mismatch_and_conflicting_shared_imports_stop_the_plan(self):
        with self.assertRaisesRegex(RuntimeError,"schema"):
            plan_variants([{"Type":"DataTable","Rows":{},"Properties":{}}],table({}),"1033","1033001","1033504")
        default={"a":row("1033001","left_gun_play"),"b":row("1033001","left_gun_play")}
        source={"a":row("1033504","left_gun_play"),"b":row("1033001","left_gun_play")}
        with self.assertRaisesRegex(RuntimeError,"conflicting"):
            plan_variants(table(default),table(source),"1033","1033001","1033504")
if __name__=="__main__":
    unittest.main()

