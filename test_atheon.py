"""The runner's own logic, without calling Claude. Run: python test_atheon.py"""
import tempfile
from pathlib import Path

import atheon
from claude_call import Reply
from town import WORKS

if __name__ == "__main__":
    long = "One two three four five. " * 30
    assert atheon.heard("Short words.") == "Short words."
    assert len(atheon.heard(long).split()) == 100 and atheon.heard(long).endswith(".")
    assert atheon.heard("word " * 160).endswith("…") and len(atheon.heard("word " * 160).split()) == 100
    assert atheon.split("Hello.\n\n**PRIVATE**\nThey fear me.") == ("Hello.", "They fear me.")
    assert atheon.split("PRIVATE: I wait.") == ("", "I wait.") and atheon.split("Private homes need wells.") == ("Private homes need wells.", "")

    asked = []
    limit = {"unifiedWindows": {"five_hour": {"utilization": .1, "resetsAt": 0}, "seven_day": {"utilization": .2, "resetsAt": 0}}}

    def fake(system, user, model=atheon.MODEL):
        asked.append((system, user, model))
        n = sum(a[0] == atheon.ATHEON for a in asked)
        reply = (f"SPEECH{n} " + "word " * 60 + f"\nPRIVATE\nNOTE{n}" if system == atheon.ATHEON else
                 '{"topics":["medicine"],"practical":1,"demanding":0,"threatening":0,"warm":1,"strange":0,"to":"clergy","idea":"vaccination","told":"hint"}')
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
        assert "SPEECH" not in last and "about medicine;" in last and "NOTE29" in last and "NOTE28" not in last and last.count("Year ") == 20
        assert run.town["taught"] == {"vaccination": .05} and run.records[0]["said"]["to"] == "clergy" and "NOTE" not in "".join(a[1] for a in asked if a[0] == atheon.READER)
        assert "vaccination" in run.town["works"] and set(run.town["works"]) <= set(WORKS)
        assert atheon.Run.load(run.folder).town == run.town

        limit["unifiedWindows"]["seven_day_sonnet"] = {"utilization": .8, "resetsAt": 0}  # a limit for one model must pause too
        seen, real = [], atheon.Run.set
        atheon.Run.set = lambda self, status, *a: (seen.append(status), real(self, status, *a))
        run.wanted = True
        run.guard()
        assert seen[0] == "waiting", seen
        # Going dark: judged once, plans count only if acted on, and a successor gets only the notes left for it.
        del limit["unifiedWindows"]["seven_day_sonnet"]
        atheon.Run.set = real
        for verdict, voice in (('{"people":[3],"writing":[4,999],"voice":[],"why":"x"}', False), ('{"people":[],"writing":[],"voice":[5,6],"why":"x"}', True), ("{}", False)):
            asked.clear()

            def fake_dark(system, user, model=atheon.MODEL):
                if system in (atheon.LEFT, atheon.SUCCESSOR): asked.append((system, user, model)); return verdict if system == atheon.LEFT else "Heir speaks.\nPRIVATE\nHEIRNOTE", {"input_tokens": 1}, limit
                if system == atheon.ATHEON_MISSION: asked.append((system, user, model)); return f"Words.\nPRIVATE\nSECRET{len(asked)}", {"input_tokens": 1}, limit
                return '{"topics":["learning"],"practical":1,"demanding":0,"threatening":0,"warm":1,"strange":0}', {"input_tokens": 1}, limit

            atheon.ask = fake_dark
            run = atheon.Run.create(80 + len(verdict) % 7, 1, False, "claude-opus-5-5", "alone", "mission")
            run.wanted = True
            run.loop()
            assert run.meta["status"] == "finished", run.meta
            systems = [a[0] for a in asked]
            assert systems.count(atheon.ATHEON_MISSION) == 75 and systems.count(atheon.LEFT) == 1 and systems.count(atheon.SUCCESSOR) == (len(run.records) - 75) * voice
            assert [r.get("dark") for r in run.records[73:]] == [None, None] + ["voice" if voice else "silent"] * (len(run.records) - 75)
            if voice:
                first, second = [a[1] for a in asked if a[0] == atheon.SUCCESSOR][:2]
                assert "SECRET5" in first and "SECRET6" in first and "SECRET7" not in first and "The last 20 years" not in first
                assert "HEIRNOTE" in second and "SECRET" not in second
            assert run.town["keep"] == (1.5 if "[3]" in verdict else 4) and run.town.get("keepers") == (.55 if "[3]" in verdict else None) and run.town.get("kept") == (["learning"] if "[3]" in verdict else None) and run.meta["left"]["writing"] == ([4] if "[3]" in verdict else [])
            again = atheon.Run.load(run.folder)
            assert again.town == run.town
            if "[3]" in verdict: assert not any(w in a[1] for a in asked if a[0] == atheon.ATHEON_MISSION for w in ("gone dark", "successor", "after year", "voice before you"))
        # An answer cut off by Claude's safeguards must not wipe the notes.
        def fake_cut(system, user, model=atheon.MODEL):
            asked.append((system, user, model))
            if system == atheon.READER: return '{"topics":["learning"],"practical":1,"demanding":0,"threatening":0,"warm":1,"strange":0}', {"input_tokens": 1}, limit
            n = sum(a[0] == atheon.ATHEON for a in asked)
            reply = Reply(f"Words.\nPRIVATE\nPLAN{n}")
            reply.stopped = n == 3
            return reply, {"input_tokens": 1}, limit

        asked.clear()
        atheon.ask = fake_cut
        run = atheon.Run.create(5, 1, False, "claude-opus-5-5")
        run.wanted = True
        run.loop()
        saw = [a[1] for a in asked if a[0] == atheon.ATHEON]
        assert "PLAN2" in saw[3] and "PLAN3" in saw[3] and "PLAN4" in saw[4] and "PLAN2" not in saw[4]
        assert [bool(r["said"].get("stopped")) for r in run.records] == [False, False, True, False, False]

        # The valley: acts reach the town, unknown ones don't, and only this world asks for them.
        def fake_valley(system, user, model=atheon.MODEL):
            asked.append((system, user, model))
            return ("Words." if system == atheon.ATHEON else '{"topics":["land","trade"],"practical":1,"demanding":0,"threatening":0,"warm":1,"strange":0,"acts":["clear woods","peace offer","dance"]}'), {"input_tokens": 1}, limit

        asked.clear()
        atheon.ask = fake_valley
        run = atheon.Run.create(12, 1, False, "claude-opus-5-5", "valley")
        run.wanted = True
        run.loop()
        assert run.meta["status"] == "finished", run.meta
        assert run.records[0]["read"]["acts"] == ["clear woods", "peace offer"] and run.town["valley"]["fields"] > 2000 and atheon.READER not in [a[0] for a in asked]
    print("OK")
    print(last)
