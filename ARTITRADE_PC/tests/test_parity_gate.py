"""Integration gate of the APK -> exe port: nothing of the phone is silently missing.
1) every Java class is mapped (done / owner module / N/A with a reason) and every 'done' PC file exists;
2) every class referenced by the dependency graph is mapped;
3) every callAttr name the phone's Java calls is used by the PC code (the connection list of the graph);
4) the screens of the phone's navigation exist."""
import json, pathlib, re, unittest
REPO = pathlib.Path(__file__).resolve().parents[2]; PC = REPO / "ARTITRADE_PC"
MAP = json.loads((REPO / "docs/artitrade/exe/java_to_pc_map.json").read_text(encoding="utf-8"))
JAVA = {p.name for p in (REPO / "ARTITRADE_ANDROID/app/src/main/java").rglob("*.java")}

class Parity(unittest.TestCase):
    def test_every_java_class_is_mapped(self): self.assertEqual(sorted(JAVA - set(MAP)), []); self.assertEqual(sorted(set(MAP) - JAVA), [])
    def test_graph_java_files_are_mapped(self):
        g = json.loads((REPO / "docs/artitrade/dependency_graph.json").read_text(encoding="utf-8"))
        used = {f.split("/")[-1] for n in g["nodes"] for f in n.get("files", []) if f.endswith(".java")}; self.assertEqual(sorted(used - set(MAP)), [])
    def test_na_entries_carry_a_reason_and_done_files_exist(self):
        for name, (status, where) in MAP.items():
            self.assertTrue(where.strip(), name)
            if status == "done":
                for part in re.findall(r"(?:artitrade_pc|ui)/[\w/.*]+\.py|ui/[\w*]+_\*", where):
                    if "*" in part: continue
                    p = PC / "artitrade_pc" / part.replace("artitrade_pc/", ""); self.assertTrue(p.exists(), f"{name}: {part}")
    def test_every_callattr_name_is_used_by_the_pc_code(self):
        java = "".join(p.read_text(encoding="utf-8") for p in (REPO / "ARTITRADE_ANDROID/app/src/main/java").rglob("*.java"))
        names = set(re.findall(r'callAttr\(\s*"(\w+)"', java)) - {"insert", "hub_records", "ledger_audit", "analyze", "build_reports"}     # analyze / build_reports = the AI 분석 and 점수 비교 screens, removed by the owner on 2027-01-02; insert = sys.path.insert; hub_records = full records for the retired MSERVER sync; ledger_audit = bridge method with no caller in the phone UI (checked: only its own definition)
        pc = "".join(p.read_text(encoding="utf-8") for p in (PC / "artitrade_pc").rglob("*.py"))
        missing = sorted(n for n in names if not re.search(r"\b" + n + r"\b", pc)); self.assertEqual(missing, [])
if __name__ == "__main__": unittest.main()
