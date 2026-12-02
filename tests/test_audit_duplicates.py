import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
from audit_duplicates import scan_part


class DuplicateAuditChecks(unittest.TestCase):
    def test_export_index_and_separated_groups_do_not_hide_repeats(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "release.zip"
            member = "2024/teams.csv"
            with ZipFile(path, "w") as z:
                z.writestr(member, ",match_id,name\n0,91,Alpha\n1,92,Beta\n2,91,Alpha\n3,91,Gamma\n")
            _, _, ids, counts, repeated = scan_part((path, member))
        self.assertEqual(ids, {91, 92})
        self.assertEqual(repeated, {91})
        self.assertEqual(counts["identicalExtraRows"], 1)
        self.assertEqual(counts["extraRowsAtKey"], 2)
        self.assertEqual(counts["groupsWithRepeatedKey"], 1)

    def test_public_audit_and_dashboard_exports_agree(self):
        data = json.loads((ROOT / "docs/data/duplicate-audit.json").read_text())
        self.assertEqual(data["csvFiles"], 233)
        source = data["tables"]["main_metadata"]
        self.assertEqual(source["rows"], source["distinctMatchIds"])
        self.assertEqual(source["distinctMatchIds"], 211051)
        self.assertEqual(data["tables"]["teams"]["matchesWithRepeatedKey"], 72)
        self.assertEqual(data["tables"]["Constants.Abilities"]["identicalExtraRows"], 7)
        exports = data["dashboardExports"]
        for report in exports.values():
            self.assertEqual(report["repeatedMatchIdEntries"], 0)
            self.assertEqual(report["idsOutsideMatchList"], 0)
        self.assertEqual(exports["matchCheckpoints"]["sourceMatchesMissing"], 0)
        self.assertEqual(exports["scheduling"]["matchesWithRepeatedSourceTeamRows"], 22)
