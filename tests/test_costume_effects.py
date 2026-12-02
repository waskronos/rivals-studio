import sys,struct,unittest,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine'))
import costume_effects as c

def bank(clips):
    index=b'';payload=b''
    for mid,clip in clips.items():index+=struct.pack('<III',mid,len(payload),len(clip));payload+=clip
    return b''.join(tag+struct.pack('<I',len(data))+data for tag,data in [(b'BKHD',b'header'),(b'DIDX',index),(b'DATA',payload),(b'HIRC',struct.pack('<I',0))])

class CostumeEffects(unittest.TestCase):
    def test_self_identity_preserves_imports(self):
        old='/Game/Marvel/VFX/Particles/Characters/1234/1234500/123441/NS_Test_2';new=old.replace('1234500','1234001')
        dependency='/Game/Marvel/VFX/Meshes/Characters/1234/1234500/SM_Test'
        def string(s):return struct.pack('<i',len(s)+1)+s.encode()+b'\0'
        data=string(old)+string(old[:-2])+string(dependency)
        result,edits=c.remap_identity(data,old,new)
        self.assertEqual(len(edits),2);self.assertIn(dependency.encode(),result);self.assertEqual(len(data),len(result))

    def test_bank_keeps_graph_and_unchanged_media(self):
        original=bank({10:b'RIFFone',20:b'RIFFtwo'})
        result=c.replace_media(original,{10:b'RIFFreplacementlonger'})
        self.assertEqual(c.embedded(result),{10:b'RIFFreplacementlonger',20:b'RIFFtwo'})
        self.assertEqual(dict(c.chunks(original))[b'HIRC'],dict(c.chunks(result))[b'HIRC'])
        with self.assertRaises(ValueError):c.replace_media(original,{30:b'RIFFno'})

    def test_particle_match_uses_selected_costume_and_excludes_lobby(self):
        with tempfile.TemporaryDirectory() as t:
            base=Path(t)/'Marvel/Content/Marvel/VFX/Particles/Characters/1234'
            for skin in ['1234001','1234500']:
                for name in ['123441/NS_End.uasset','Lobby/NS_Lobby.uasset']:
                    p=base/skin/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'asset')
            matches,skipped=c.particle_pairs(t,'1234','1234001','1234500')
            self.assertEqual(len(matches),1);self.assertEqual(len(skipped),1)

    def make_slot(self,root,hero,costume,slot,files):
        base=Path(root)/'Marvel/Content/Marvel/Characters'/hero/costume/'Slots/UpgradedSkinFX'/slot
        for name in files:
            p=base/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'asset')

    def test_slot_effects_pair_with_default_and_leave_cues_alone(self):
        with tempfile.TemporaryDirectory() as t:
            self.make_slot(t,'1031','1031308','3910310002',['103171/NS_103171_Loop_01.uasset','103171/NS_103171_Ring_01.uasset','Cue_Ability_Loop_10317101_BP.uasset'])
            self.make_slot(t,'1031','1031001','3910310001',['103171/NS_103171_Loop_01.uasset','Cue_Ability_Loop_10317101_BP.uasset'])
            matches,skipped=c.slot_pairs(t,'1031','1031001','1031308')
            self.assertEqual([m[0].name for m in matches],['NS_103171_Loop_01.uasset'])
            self.assertIn('1031001',str(matches[0][1]))
            self.assertEqual([(Path(s['asset']).name,s['reason']) for s in skipped],[('NS_103171_Ring_01.uasset','no_default_counterpart')])

    def test_slot_effects_refuse_ambiguous_default_slots(self):
        with tempfile.TemporaryDirectory() as t:
            self.make_slot(t,'1031','1031308','3910310002',['103171/NS_103171_Loop_01.uasset'])
            for slot in ['3910310001','3910310003']:self.make_slot(t,'1031','1031001',slot,['103171/NS_103171_Loop_01.uasset'])
            matches,skipped=c.slot_pairs(t,'1031','1031001','1031308')
            self.assertEqual(matches,[]);self.assertEqual(skipped[0]['reason'],'ambiguous_default_slot')

    def test_slot_effects_ignore_costumes_without_slots(self):
        with tempfile.TemporaryDirectory() as t:
            self.make_slot(t,'1031','1031001','3910310001',['103171/NS_103171_Loop_01.uasset'])
            self.assertEqual(c.slot_pairs(t,'1031','1031001','1031999'),([],[]))

    def test_slot_identity_lengths_match_between_costume_and_default(self):
        old='/Game/Marvel/Characters/1031/1031308/Slots/UpgradedSkinFX/3910310002/103171/NS_103171_Loop_01'
        new='/Game/Marvel/Characters/1031/1031001/Slots/UpgradedSkinFX/3910310001/103171/NS_103171_Loop_01'
        def string(s):return struct.pack('<i',len(s)+1)+s.encode()+b'\0'
        result,edits=c.remap_identity(string(old),old,new)
        self.assertEqual(len(edits),1);self.assertIn(new.encode(),result)

    def test_play_probe_ignores_reset_ancestry(self):
        text='EVENT  sfx_1234001_q_play (3 action(s))\n  ACTION Play x\n    SOUND  media 10\n  ACTION ResetPlaylist x\n    SOUND  media 99\n  ACTION Play x\n    SOUND  media 20\n'
        self.assertEqual(c.play_actions(text),[[10],[20]])

if __name__=='__main__':unittest.main()
