import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from maya_rig_toolkit.core.matrix_utils import matrix_max_delta
from maya_rig_toolkit.modules.rest_manager import save_snapshot

class RestSerializationTests(unittest.TestCase):
    def test_matrix_delta(self): self.assertEqual(matrix_max_delta([1.0]*16,[1.0]*16),0.0)
    def test_json_round_trip(self):
        value={"schemaVersion":1,"joints":[{"name":"|root|M_pelvis_ENV","worldMatrix":[1.0]*16}]}
        self.assertEqual(json.loads(json.dumps(value)),value)
    def test_snapshot_save_refuses_to_overwrite_existing_reference(self):
        value={"schemaVersion":1,"rigId":"test","moduleId":"spine","joints":[]}
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"rest.json"
            self.assertEqual(Path(save_snapshot(value, str(path))), path)
            with self.assertRaises(FileExistsError):
                save_snapshot(value, str(path))
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), value)

    def test_failed_snapshot_write_removes_partial_file(self):
        value={"schemaVersion":1,"rigId":"test","moduleId":"spine","joints":[]}
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"rest.json"
            with patch("maya_rig_toolkit.modules.rest_manager.json.dump",
                       side_effect=OSError("simulated JSON write failure")):
                with self.assertRaisesRegex(OSError, "simulated JSON write failure"):
                    save_snapshot(value, str(path))
            self.assertFalse(path.exists())

if __name__=="__main__": unittest.main()
