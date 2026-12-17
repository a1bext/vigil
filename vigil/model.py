"""Small, reproducible supervised model. Only the standard library is needed."""
import math
import random
from datetime import datetime, timedelta, timezone

SEED = 2027
START = datetime(2026, 11, 5, tzinfo=timezone.utc)
FEATURES = ("New device", "New country", "Unusual hour", "Failed attempts")
COUNTRIES = ["India", "Singapore", "United Kingdom", "Germany", "United States",
             "Canada", "Australia", "Japan", "France", "Netherlands", "Brazil", "Spain"]
DEVICES = ["Windows", "macOS", "Android", "iOS", "Linux"]
NAMES = """Anika Rao,Noah Wilson,Maya Chen,Ravi Menon,Sara Kim,Ethan Brooks,
Leah Khan,Arjun Nair,Zara Ali,Alex Morgan,Isha Patel,Theo Cruz,
Nina Roy,Sam Rivera,Meera Shah,Daniel Park,Amir Shah,Olivia Hall,
Kai Sato,Nora Lee,Nikhil Das,Isla Carter,Lucas Martin,Priya Iyer,
Vera Singh,Oscar Lee,Ava Baker,Asha Roy,Felix Kumar,Emily Tan,
Liam West,Alia George,Robin Lane,Rohan Bose,Ella Scott,Aaron Jacob,
Leo Ortiz,Kavya Jain,Grace Thomas,Owen Reed,Harper Miller,Ari Jones,
Rachel David,Adil Ahmed,Dev Joshi,Clara Lewis,Omar Ali,Heidi Wang""".replace("\n", "").split(",")


def accounts():
    """Synthetic reference profiles are fixed before the observation window."""
    rng = random.Random(SEED)
    return [dict(user=f"u{i+1:02}", name=name,
                 home=COUNTRIES[i % len(COUNTRIES)], usual=rng.choice(DEVICES),
                 hour=rng.randrange(24)) for i, name in enumerate(NAMES)]


PROFILES = {p["user"]: p for p in accounts()}


def features(event):
    p = PROFILES[event["user"]]
    hour = datetime.fromisoformat(event["at"]).hour
    diff = abs(hour - p["hour"])
    return (int(event["device"] != p["usual"]), int(event["country"] != p["home"]),
            int(min(diff, 24 - diff) >= 6), min(event["failures"], 6) / 6)


def generate():
    """Draw the latent class first, then overlapping observations conditional on it."""
    rng = random.Random(SEED + 1)
    for day in range(42):
        for _ in range(rng.randint(94, 142)):
            p = rng.choice(list(PROFILES.values()))
            anomaly = rng.random() < 0.065

            def alternative(items, usual, likelihood):
                if rng.random() < likelihood:
                    return rng.choice([v for v in items if v != usual])
                return usual

            dev = alternative(DEVICES, p["usual"], 0.77 if anomaly else 0.13)
            country = alternative(COUNTRIES, p["home"], 0.64 if anomaly else 0.055)
            off_hours = rng.random() < (0.60 if anomaly else 0.09)
            offset = rng.randint(6, 18) if off_hours else rng.randint(-5, 5)
            at = START + timedelta(days=day, hours=(p["hour"] + offset) % 24,
                                   minutes=rng.randrange(60), seconds=rng.randrange(60))
            failed = rng.choices([0, 1, 2, 3, 4, 5, 6, 8],
                                 weights=([23, 13, 10, 10, 13, 12, 11, 8] if anomaly
                                          else [69, 17, 7, 3, 2, 1, 0.7, 0.3]))[0]
            yield day, dict(user=p["user"], at=at.isoformat(), country=country,
                            device=dev, failures=failed), int(anomaly)


def probability(weights, values):
    z = weights[0] + sum(w*x for w, x in zip(weights[1:], values))
    return 1 / (1 + math.exp(-z))


def fit(rows, epochs=95):
    """Logistic regression by mini-batch gradient descent with L2 regularization."""
    rng = random.Random(SEED)
    data = list(rows)
    weights = [0.0] * 5
    batch = 64
    for epoch in range(epochs):
        rng.shuffle(data)
        rate = 0.65 / (1 + epoch / 55)
        for start in range(0, len(data), batch):
            block = data[start:start+batch]
            gradient = [0.0] * 5
            for x, label in block:
                error = probability(weights, x) - label
                gradient[0] += error
                for j, value in enumerate(x, 1):
                    gradient[j] += error * value
            for j in range(5):
                penalty = 0.0003 * weights[j] if j else 0
                weights[j] -= rate * (gradient[j] / len(block) + penalty)
    return weights


def metrics(pairs, threshold):
    tp = fp = fn = tn = 0
    for score, label in pairs:
        if score >= threshold:
            if label:
                tp += 1
            else:
                fp += 1
        elif label:
            fn += 1
        else:
            tn += 1
    return dict(tp=tp, fp=fp, tn=tn, fn=fn, precision=tp/max(1, tp+fp),
                recall=tp/max(1, tp+fn), f1=2*tp/max(1, 2*tp+fp+fn))


def score(weights, event):
    return round(probability(weights, features(event)) * 100, 2)


def train():
    train_set, validation, test = [], [], []
    for day, event, label in generate():
        if day < 28:
            train_set.append((features(event), label))
        elif day < 35:
            validation.append((event, label))
        else:
            test.append((event, label))
    weights = fit(train_set)
    val_scores = [(score(weights, e), y) for e, y in validation]
    # Tie-breaking towards a higher threshold reduces review volume.
    cutoff = max(range(1, 100), key=lambda t: (metrics(val_scores, t)["f1"], t))
    test_scores = [(score(weights, e), y) for e, y in test]
    baseline = [(int(e["failures"] >= 3), y) for e, y in test]
    report = dict(threshold=cutoff, weights=weights, features=FEATURES, seed=SEED,
                  sizes=[len(train_set), len(validation), len(test)],
                  validation=metrics(val_scores, cutoff), test=metrics(test_scores, cutoff),
                  baseline=metrics(baseline, 1),
                  curve=[metrics(test_scores, t) for t in range(1, 100)])
    return report, sorted(test, key=lambda row: row[0]["at"])
