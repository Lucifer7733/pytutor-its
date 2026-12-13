"""Score a usability session file. Usage: python eval/sus_score.py results/usability.csv

CSV columns: participant,q1,...,q10,T1,T2,T3,T4,T5
  q1..q10: SUS answers 1 (strongly disagree) .. 5 (strongly agree)
  T1..T5:  complete | partial | failed
Standard SUS scoring: odd items contribute (answer - 1), even items (5 - answer);
the sum is multiplied by 2.5 to give 0-100.
"""
import csv
import statistics
import sys


def sus(row):
    vals = [int(row[f"q{i}"]) for i in range(1, 11)]
    if any(v < 1 or v > 5 for v in vals):
        raise ValueError(f"{row['participant']}: answers must be 1-5")
    return 2.5 * sum((v - 1) if i % 2 == 0 else (5 - v) for i, v in enumerate(vals))


def main(path):
    rows = list(csv.DictReader(open(path, newline="")))
    if not rows:
        sys.exit("No participants in file")
    scores = {r["participant"]: sus(r) for r in rows}
    for p, s in scores.items():
        print(f"{p}: SUS = {s:.1f}")
    vals = list(scores.values())
    sd = statistics.stdev(vals) if len(vals) > 1 else 0.0
    print(f"\nParticipants: {len(vals)}  Mean SUS: {statistics.mean(vals):.1f}  SD: {sd:.1f}")
    for t in ("T1", "T2", "T3", "T4", "T5"):
        done = sum(r[t].strip().lower() == "complete" for r in rows)
        print(f"{t}: {done}/{len(rows)} complete")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "results/usability.csv")
