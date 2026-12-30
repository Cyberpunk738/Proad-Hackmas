import unittest
from codex_planner import validate_choice
class PlannerTests(unittest.TestCase):
    def test_valid_choice(self):
        self.assertEqual(validate_choice({"choice":1},[{},{}]),1)
    def test_invalid_choices(self):
        for v in ({"choice":True},{"choice":-1},{"choice":2},{"choice":"0"},{"choice":0,"command":"ls"},[],None):
            with self.subTest(v=v),self.assertRaises(ValueError):validate_choice(v,[{},{}])
if __name__=="__main__":unittest.main()
