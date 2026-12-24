"""Compare the verdicts with your labels. Usage: python matching/evaluate.py

The pairs were picked because they look alike, so recall is measured on this
sample only, not on every possible pair.
"""
import csv


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return {r[0]: r[1:] for r in list(csv.reader(f, delimiter=";"))[1:]}


def scores(truth, predicted):
    hit = sum(t and p for t, p in zip(truth, predicted))
    return (hit / sum(predicted) if sum(predicted) else 0), (hit / sum(truth) if sum(truth) else 0)


def main():
    labels = {k: v[0].strip().lower() for k, v in read("data/pairs_to_label.csv").items() if v[0].strip()}
    unknown = set(labels.values()) - {"same", "variant", "different"}
    if unknown or not labels:
        raise SystemExit(f"Unknown labels: {unknown}" if unknown else "No label yet.")
    pred = read("data/pairs_predicted.csv")
    truth = [labels[k] == "same" for k in labels]
    print(f"{len(labels)} labelled pairs, {sum(truth)} are the same product")
    for title, guess in (("rules", [pred[k][0] == "same" for k in labels]),
                         ("text only (score >= 0.8)", [float(pred[k][1]) >= 0.8 for k in labels])):
        precision, recall = scores(truth, guess)
        print(f"{title}: precision {precision:.0%}, recall {recall:.0%}")


if __name__ == "__main__":
    main()
