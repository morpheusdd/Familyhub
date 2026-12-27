import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1] / "custom_components" / "familyhub"))
import mealplan as m

S = "2026-01-01"
M = lambda day, title, **k: {"id": day + title, "type": "meal", "date": day, "title": title, "notes": "", "url": "", **k}
P = lambda **k: {"2027-01-" + d[1:]: {"titel": t, "rezept": "r" + t if t[0] == "R" else ""} for d, t in k.items()}
D = lambda n: f"2027-01-{n:02}"
T = lambda rows: {r["date"]: r["title"] for r in rows if r["type"] == "meal"}


class Plan(unittest.TestCase):
    def test_first_run_merges_and_loses_nothing(self):
        rows = [M(D(1), "Nur im Hub"), M(D(2), "Hänchen", notes="n"), M(D(3), "-"), {"id": "t", "type": "task", "title": "x"}]
        plan = P(d02="Hähnchen", d04="Reis")
        changes = m.local_changes(rows, plan, None, S)
        self.assertEqual(changes, {D(1): {"titel": "Nur im Hub", "rezept": ""}})
        plan[D(1)] = {"titel": "Nur im Hub", "rezept": ""}
        new = m.apply_plan(rows, plan, S)
        self.assertEqual(T(new), {D(1): "Nur im Hub", D(2): "Hähnchen", D(3): "-", D(4): "Reis"})
        self.assertEqual(new[1]["type"], "meal" if new[1]["date"] else ""); self.assertIn("t", [r["id"] for r in new])
        self.assertIs(m.apply_plan(new, plan, S), new)
        self.assertEqual(m.local_changes(new, plan, m.agreed(plan, S), S), {})

    def test_changes_in_hub(self):
        plan = P(d01="Reis", d02="Rahm", d03="Fisch"); base = m.agreed(plan, S); rows = m.apply_plan([], plan, S)
        self.assertEqual(next(r for r in rows if r["title"] == "Rahm")["recipe"], "rRahm")
        swap = [{**r, "date": {D(1): D(2), D(2): D(1)}.get(r["date"], r["date"])} for r in rows]
        self.assertEqual(m.local_changes(swap, plan, base, S), {D(1): {"titel": "Rahm", "rezept": "rRahm"}, D(2): {"titel": "Reis", "rezept": "rReis"}})
        gone = [r for r in rows if r["date"] != D(3)]
        self.assertEqual(m.local_changes(gone, plan, base, S), {D(3): None})
        dash = [{**r, "title": "-"} if r["date"] == D(3) else r for r in rows]
        self.assertEqual(m.local_changes(dash, plan, base, S), {D(3): None})
        self.assertEqual(T(m.apply_plan(dash, {k: v for k, v in plan.items() if k != D(3)}, S))[D(3)], "-")

    def test_changes_in_kochbuch(self):
        plan = P(d01="Reis", d02="Fisch"); base = m.agreed(plan, S); rows = m.apply_plan([], plan, S)
        rows = [{**r, "notes": "Notiz " + r["title"]} for r in rows]
        new = P(d01="Fisch", d03="Rahm")
        self.assertEqual(m.local_changes(rows, new, base, S), {})
        out = m.apply_plan(rows, new, S)
        self.assertEqual(T(out), {D(1): "Fisch", D(3): "Rahm"}); self.assertEqual(out[0]["notes"], "Notiz Fisch")

    def test_backup_or_reset_does_not_empty_the_plan(self):
        plan = P(**{f"d{i:02}": f"Gericht {i}" for i in range(1, 9)}); base = m.agreed(plan, S)
        self.assertEqual(m.local_changes([], plan, base, S), {})
        self.assertEqual(len(T(m.apply_plan([], plan, S))), 8)
        rows = m.apply_plan([], plan, S)
        self.assertEqual(len(m.local_changes(rows, {}, base, S)), 8)  # Kochbuch reset: fill it again

    def test_edit_during_sync_is_kept(self):
        plan = P(d01="Reis"); rows = [M(D(1), "Neu")]
        self.assertEqual(T(m.apply_plan(rows, plan, S, {D(1): "reis"})), {D(1): "Neu"})


if __name__ == "__main__":
    unittest.main()
