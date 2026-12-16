"""The runner's own logic, without calling Claude. Run: python test_atheon.py"""
import tempfile
from pathlib import Path

import atheon
from town import WORKS

if __name__ == "__main__":
    long = "One two three four five. " * 12
    assert atheon.heard("Short words.") == "Short words."
    assert len(atheon.heard(long).split()) == 40 and atheon.heard(long).endswith(".")
    assert atheon.heard("word " * 60).endswith("…") and len(atheon.heard("word " * 60).split()) == 40

    asked = []
    limit = {"unifiedWindows": {"five_hour": {"utilization": .1, "resetsAt": 0}, "seven_day": {"utilization": .2, "resetsAt": 0}}}

    def fake(system, user, model=atheon.MODEL):
        asked.append((system, user, model))
        n = sum(a[0] == atheon.ATHEON for a in asked)
        reply = ('{"to":"everyone","words":"' + f"SPEECH{n} " + "word " * 60 + '","why":"w","remember":"NOTE%d"}' % n if system == atheon.ATHEON else
                 '{"topics":["medicine"],"practical":1,"demanding":0,"threatening":0,"warm":1,"strange":0,"idea":"vaccination"}')
        return reply, {"input_tokens": 1, "output_tokens": 1}, limit

    atheon.ask, atheon.check_plan_login = fake, lambda: "pro"
    with tempfile.TemporaryDirectory() as d:
        atheon.RUNS = Path(d)
        run = atheon.Run.create(30, 1, False, "claude-sonnet-5-5")
        run.wanted = True
        run.loop()
        assert run.meta["status"] == "finished", run.meta
        assert {a[2] for a in asked if a[0] == atheon.ATHEON} == {"claude-sonnet-5-5"} and {a[2] for a in asked if a[0] == atheon.READER} == {atheon.MODEL}
        last = [a[1] for a in asked if a[0] == atheon.ATHEON][-1]
        assert "SPEECH" not in last and "NOTE29" in last and "NOTE28" not in last and last.count("Year ") == 20
        assert "vaccination" in run.town["works"] and set(run.town["works"]) <= set(WORKS)
        assert atheon.Run.load(run.folder).town == run.town

        limit["unifiedWindows"]["seven_day_sonnet"] = {"utilization": .8, "resetsAt": 0}  # a limit for one model must pause too
        seen, real = [], atheon.Run.set
        atheon.Run.set = lambda self, status, *a: (seen.append(status), real(self, status, *a))
        run.wanted = True
        run.guard()
        assert seen[0] == "waiting", seen
    print("OK")
    print(last)
