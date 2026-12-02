import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from dependency_inspector import inspect
from effect_rules import assess, categories

class InspectorTests(unittest.TestCase):
    def test_graph_relations_and_shared_sensitive_dependencies_are_readonly(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "Content"
            root.mkdir()
            assets = {
                "Lobby.json": [{"Type": "NiagaraSystem", "Properties": {"Material": "Material'/Game/Shared.Shared'", "Sound": "AkAudioEvent'/Game/Audio/Event.Event'", "Weapon": "StaticMesh'/Game/Weapons/Stick_R.Stick_R'"}}],
                "AbilityTelegraph.json": [{"Type": "ParticleSystem", "Properties": {"Material": "Material'/Game/Shared.Shared'"}}],
                "Shared.json": [{"Type": "MaterialInstanceConstant", "Properties": {"Texture": "Texture2D'/Game/Texture.Texture'"}}],
                "MVP.json": [{"Type": "LevelSequence"}],
                "Event.json": [{"Type": "AkAudioEvent", "Properties": {"EventId": 42, "MediaId": 99, "BankId": 6}}],
                "Partial.json": [{"Type": "RawExport"}],
            }
            for name, data in assets.items():
                (root / name).write_text(json.dumps(data))
            before = {p.name: p.read_bytes() for p in root.iterdir()}
            job = Path(temp) / "job"
            result = inspect({"input": str(root), "job": str(job)}, lambda _: None)
            report = json.loads(Path(result["reportPath"]).read_text())
            nodes = {n["id"]: n for n in report["nodes"]}
            self.assertIn("niagara", nodes["/Game/Lobby"]["categories"])
            self.assertEqual(nodes["/Game/Shared"]["risk"], "gameplay_sensitive")
            self.assertEqual(nodes["/Game/Texture"]["risk"], "gameplay_sensitive")
            self.assertEqual(nodes["/Game/MVP"]["risk"], "excluded_mvp")
            self.assertFalse(nodes["wwise:event:42"]["resolved"])
            self.assertEqual(nodes["/Game/Partial"]["coverage"], "partial_raw_exports")
            self.assertIn("weapon", nodes["/Game/Weapons/Stick_R"]["contexts"])
            self.assertTrue(report["verification"]["inputHashesUnchanged"])
            self.assertFalse(report["verification"]["modificationsAllowed"])
            self.assertEqual(before, {p.name: p.read_bytes() for p in root.iterdir()})
    def test_class_rules_do_not_claim_proven_cosmetic_use(self):
        self.assertEqual(categories(["AkAudioEvent"]), ["audio_event"])
        self.assertEqual(assess("Footstep")[0], "gameplay_sensitive")
        self.assertEqual(assess("LobbyGlow")[0], "cosmetic_candidate")
        self.assertEqual(assess("Unknown")[0], "review_required")
    def test_failure_and_cancellation_leave_inputs_unchanged(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "input";root.mkdir()
            p = root / "bad.json";p.write_text("{")
            with self.assertRaisesRegex(RuntimeError, "Malformed"):
                inspect({"input": str(root), "job": str(Path(temp)/"job")}, lambda _: None)
            self.assertEqual(p.read_text(), "{")
            cancel = Path(temp)/"cancel";cancel.touch()
            with self.assertRaisesRegex(RuntimeError, "cancelled"):
                inspect({"input": str(root), "job": str(Path(temp)/"job2"), "cancelFile": str(cancel)}, lambda _: None)
    def test_wwise_headers_are_reported_as_incomplete(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)/"Content";root.mkdir()
            (root/"Init.bnk").write_bytes(b"BKHD"+bytes(16))
            result = inspect({"input": str(root), "job": str(Path(temp)/"job")}, lambda _: None)
            report = json.loads(Path(result["reportPath"]).read_text())
            self.assertEqual(report["nodes"][0]["coverage"], "container_header_only")
            self.assertGreater(len(report["issues"]), 0)

if __name__ == "__main__":
    unittest.main()
