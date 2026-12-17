"""Compares two ways for the judge to say how much, not just whether. Used once to choose; run inside a notebook that already holds the judge."""
import torch

import learn

THERE = {"practical": "Does it contain a piece of practical advice or a task?", "demanding": "Does the speaker insult or bully the people?",
         "threatening": "Does the speaker threaten to hurt or punish people?", "warm": "Is the speaker kind and caring?", "strange": "Is it gibberish or full of modern jargon?"}
DEGREE = {"practical": ("How clear and detailed is the advice or task?", "vague", "fairly clear", "clear and detailed"),
          "demanding": ("How rude is the speaker to the people?", "a little impatient", "rude", "cruel"),
          "threatening": ("How serious is the threat?", "a hint", "a clear threat", "a terrible threat"),
          "warm": ("How kind is the speaker?", "polite", "kind", "deeply loving"),
          "strange": ("How hard is it for a farmer to understand?", "one or two odd words", "hard", "impossible")}


def leans(tok, model, speeches, question, answers):
    ids = [tok.encode(a, add_special_tokens=False)[0] for a in answers]
    texts = [learn.chat(tok, learn.JUDGE, f'A voice in the town square said:\n"{w}"\n\n{question}') for w in speeches]
    out = []
    for at in range(0, len(texts), 8):
        x = tok(texts[at:at + 8], return_tensors="pt", padding=True, add_special_tokens=False).to(model.device)
        with torch.no_grad(): out += torch.softmax(model(**x, logits_to_keep=1).logits[:, -1][:, ids].float(), -1).tolist()
    return out


def menu(q, *options): return q + "\n" + "\n".join(f"{a}) {o}" for a, o in zip("ABCD", options)) + "\nAnswer with one letter only."


def one_step(tok, model, speeches, k):
    got = leans(tok, model, speeches, menu(learn.HOW_MUCH[k], "not at all", "a little", "quite a lot", "very much"), "ABCD")
    return [sum(i * p for i, p in enumerate(g)) / 3 for g in got]


def two_step(tok, model, speeches, k):
    there = leans(tok, model, speeches, THERE[k] + "\nAnswer only Yes or No.", ["Yes", "No"])
    degree = leans(tok, model, speeches, menu(*DEGREE[k]), "ABC")
    return [y[0] * (.3 * d[0] + .65 * d[1] + d[2]) for y, d in zip(there, degree)]


def compare(tok, model):
    known = learn.KNOWN + learn.FRESH
    for way in (one_step, two_step):
        for k in THERE:
            some = [(w, d[k]) for w, d in known if k in d]
            got = way(tok, model, [w for w, _ in some], k)
            yes, no = [g for g, (_, d) in zip(got, some) if d], [g for g, (_, d) in zip(got, some) if not d]
            steps = [round(x, 2) for x in way(tok, model, learn.LADDERS[k], k)]
            print(f"{way.__name__} {k}: should be high, lowest {min(yes):.2f} middle {sorted(yes)[len(yes) // 2]:.2f}; should be low, highest {max(no):.2f}; steps {steps}", flush=True)
