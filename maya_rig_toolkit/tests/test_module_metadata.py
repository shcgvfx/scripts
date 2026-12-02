import json, unittest

class MetadataSerializationTests(unittest.TestCase):
    def test_owned_node_list_serializes(self):
        nodes=["|CHARACTER_RIG_GRP|CONTROLS_GRP|M_root_CTL"]
        self.assertEqual(json.loads(json.dumps(nodes)),nodes)

if __name__=="__main__": unittest.main()
