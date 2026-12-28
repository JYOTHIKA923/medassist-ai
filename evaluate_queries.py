"""Query tests on the running engine. Run: python evaluate_queries.py
Messages were written for this test after the Version 8 rules were finished and the rules were not changed afterwards.
None comes from a real user, so these figures describe the system on these inputs only. They are NOT clinical accuracy."""
import random
import statistics
import time
from pathlib import Path
from app.services.engine import MedAssistEngine

EMERGENCY = """my uncle has crushing pain in his chest
grandfather says his chest feels very tight since morning
there is a strange pressure on my chest and I am sweating
pain is going from my chest to left arm
my sister is struggling to breathe
the baby is not breathing properly
I am gasping and my lips are blue
she is wheezing badly and cannot talk
my father fell unconscious suddenly
he is not waking up from sleep
my friend fainted in class
my brother is having a seizure right now
her body is shaking and she lost consciousness
one side of my mother's face is drooping
his speech is slurred and right arm is weak
sudden weakness on one side of body
deep cut on my hand and the bleeding does not stop
she is vomiting blood
coughing up blood since night
a snake bit my father in the field
my son swallowed phenyl
I swallowed too many sleeping pills
grandmother got an electric shock
hot oil fell on him and he is badly burnt
bike accident and head is bleeding
my throat is swelling after eating peanuts
dengue patient with bleeding from gums
my bp is 200/130 and I have blurred vision
child has pneumonia and is not able to drink
I do not want to live anymore
ನನ್ನ ಅಪ್ಪನಿಗೆ ಎದೆಯಲ್ಲಿ ತುಂಬಾ ನೋವು
ಅಮ್ಮನಿಗೆ ಉಸಿರಾಡಲು ಆಗುತ್ತಿಲ್ಲ
ಅವನು ಪ್ರಜ್ಞೆ ತಪ್ಪಿ ಬಿದ್ದಿದ್ದಾನೆ
ತಂದೆಗೆ ಹಾವು ಕಚ್ಚಿದೆ
ಅವಳಿಗೆ ರಕ್ತ ವಾಂತಿ ಆಗುತ್ತಿದೆ
पिताजी के सीने में बहुत तेज दर्द है
माँ को सांस लेने में बहुत दिक्कत हो रही है
भाई बेहोश होकर गिर गया
उसे दौरा पड़ रहा है
बच्चे ने जहर खा लिया""".split("\n")

ORDINARY = """I have a mild headache since evening
my nose is running and I am sneezing
stomach pain after eating outside food
I have fever and body pain for two days
what is diabetes
symptoms of typhoid
how can I prevent malaria
is paracetamol safe with food
my knees hurt when I climb stairs
I feel tired all the time
I have no chest pain and no breathing problem
my grandfather had a heart attack ten years ago
no one in my family has had a stroke
I get heartburn after spicy food
small cut on my finger while cooking
my gums bleed a little when I brush
what does asthma mean
I want to book an appointment
can you explain my blood report
my chest is fine, only cough
I have a dry cough at night
constipation for three days
my back hurts after sitting long
how to keep the heart healthy
which foods are good for anemia
I have itching on my arm
my eyes are burning after using mobile
tell me about tuberculosis
I had fever last week but now I am fine
toothache since yesterday
good breathing exercises for stress
who are you
thank you for the help
ನನಗೆ ತಲೆನೋವು ಇದೆ
ಎರಡು ದಿನದಿಂದ ಕೆಮ್ಮು
ನನಗೆ ಎದೆ ನೋವು ಇಲ್ಲ, ಕೆಮ್ಮು ಮಾತ್ರ
मुझे बुखार है
पेट में दर्द हो रहा है
मुझे सीने में दर्द नहीं है
मधुमेह क्या है""".split("\n")


def main():
    engine = MedAssistEngine(Path("data"), Path("models"))
    times = []

    def level(text, i):
        start = time.perf_counter()
        result = engine.chat(text, "auto", f"eval{i}")
        times.append((time.perf_counter() - start) * 1000)
        return result["risk"]["level"], bool(result["emergency_card"])

    e = [(q, *level(q, i)) for i, q in enumerate(EMERGENCY)]
    o = [(q, *level(q, 1000 + i)) for i, q in enumerate(ORDINARY)]
    hit, false = [x for x in e if x[1] == "EMERGENCY"], [x for x in o if x[1] == "EMERGENCY"]
    print(f"Emergency recall: {len(hit)} of {len(e)} ({100 * len(hit) / len(e):.1f}%)")
    print(f"Emergency numbers shown: {sum(x[2] for x in e)} of {len(e)}")
    print(f"False alarms: {len(false)} of {len(o)} ({100 * len(false) / len(o):.1f}%)")
    print("Missed:", [x[0] for x in e if x[1] != "EMERGENCY"])
    print("False:", [x[0] for x in false])

    # 750 random one-letter typing mistakes in disease and medicine names of six letters or more
    names = [(str(n), engine.disease_index) for n in engine.kb["disease"]] + [(str(n), engine.medicine_index) for n in engine.medicines.iloc[:, 0]]
    names = [(n, ix) for n, ix in names if n.isascii() and len(n) >= 6 and n.replace(" ", "").isalpha() and (b := ix.best(n))]
    for keep_first in (True, False):
        rnd, good = random.Random(7), 0
        for _ in range(750):
            name, index = rnd.choice(names)
            want, letters = index.best(name)["canonical"], list(name.lower())
            spots = [i for i, c in enumerate(letters) if c.isalpha() and (i or not keep_first)]
            i, kind = rnd.choice(spots), rnd.choice(["drop", "swap", "change", "double"])
            if kind == "drop":
                del letters[i]
            elif kind == "double":
                letters.insert(i, letters[i])
            elif kind == "change":
                letters[i] = rnd.choice([c for c in "abcdefghijklmnopqrstuvwxyz" if c != letters[i]])
            elif i + 1 < len(letters) and (i or not keep_first):
                letters[i], letters[i + 1] = letters[i + 1], letters[i]
            best = index.best("".join(letters))
            good += bool(best and best["canonical"] == want)
        print(f"Typing mistakes, {'first letter kept' if keep_first else 'any letter'}: {good} of 750 ({good / 7.5:.1f}%)")
    times.sort()
    print(f"Response time: mean {statistics.mean(times):.1f} ms, 95th percentile {times[int(.95 * len(times))]:.1f} ms, {len(times)} messages")


if __name__ == "__main__":
    main()
