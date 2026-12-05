"""
Rule-based model: the traditional hand-crafted baseline.

Hard-rule generation over pentatonic legal steps, kept as the classical
comparison.
"""

import random
import numpy as np

LEGAL_STATES = ["000", "001", "010", "011", "100"]
NOTE_NAMES = ["Gong", "Shang", "Jue", "Zhi", "Yu"]
NOTE_PITCHES = [60, 62, 64, 67, 69]

# Parameters reused from WPIM
NOTE_PITCHES_ARRAY = np.array(NOTE_PITCHES)

def calculate_distance(i, j):
    """Semitone distance from scale degree i to scale degree j."""
    p_i = NOTE_PITCHES_ARRAY[i]
    p_j = NOTE_PITCHES_ARRAY[j]
    return min(abs(p_i - p_j), 12 - abs(p_i - p_j))

# Legal step set Omega = {0, 2, 3, 4, 5, 7, 9}
LEGAL_DISTANCES = {0, 2, 3, 4, 5, 7, 9}
D = {(i, j) for i in range(5) for j in range(5) if calculate_distance(i, j) in LEGAL_DISTANCES}


def generate_rule_based_melody(length=16):
    """
    Rule-based generation: pick uniformly among legal neighbours.
    Four measures, 16 beats.
    """
    melody = [0]
    for _ in range(length - 1):
        neighbors = [j for j in range(5) if (melody[-1], j) in D]
        if not neighbors:
            neighbors = [melody[-1]]
        melody.append(random.choice(neighbors))
    return melody


def main():
    print("=" * 60)
    print("Rule-based model: traditional hard-rule baseline")
    print("=" * 60)
    print("\nNote: hard-rule generation over pentatonic legal steps, used as the classical baseline.")
    print("Only legal neighbours of the current degree are chosen.")
    print("=" * 60)

    melody = generate_rule_based_melody(32)
    print(f"Generated melody: {' '.join(NOTE_NAMES[p] for p in melody)}")

    valid_count = sum(1 for i in range(len(melody)-1)
                      if calculate_distance(melody[i], melody[i+1]) in LEGAL_DISTANCES)
    print(f"Legal-step ratio: {valid_count}/{len(melody)-1} = {valid_count/(len(melody)-1)*100:.1f}%")


if __name__ == "__main__":
    main()