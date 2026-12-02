#!/usr/bin/env python3
"""Train the project's tiny logistic-regression model on synthetic signals.

The generated data is for demonstrating on-device inference in Wokwi only.
It is not real motor-vibration data and must not be used to claim fault
diagnosis performance. This script uses Python's standard library only.
"""

import json
import math
from pathlib import Path

SEED = 20261202
WINDOW = 64
SAMPLE_RATE_HZ = 50
SAMPLES_PER_CLASS = 1200
MASK32 = 0xFFFFFFFF


class XorShift32:
    """Small deterministic RNG shared with the model-generation procedure."""

    def __init__(self, seed):
        self.state = seed & MASK32
        self.spare_gaussian = None

    def random(self):
        value = self.state
        value ^= (value << 13) & MASK32
        value ^= value >> 17
        value ^= (value << 5) & MASK32
        self.state = value & MASK32
        return self.state / 4294967296.0

    def uniform(self, low, high):
        return low + (high - low) * self.random()

    def randrange(self, stop):
        return int(self.random() * stop)

    def gauss(self, mean, sigma):
        if self.spare_gaussian is not None:
            z = self.spare_gaussian
            self.spare_gaussian = None
            return mean + sigma * z
        u1 = max(self.random(), 1e-12)
        u2 = self.random()
        radius = math.sqrt(-2.0 * math.log(u1))
        z0 = radius * math.cos(2.0 * math.pi * u2)
        self.spare_gaussian = radius * math.sin(2.0 * math.pi * u2)
        return mean + sigma * z0

    def shuffle(self, values):
        for i in range(len(values) - 1, 0, -1):
            j = self.randrange(i + 1)
            values[i], values[j] = values[j], values[i]


rng = XorShift32(SEED)


def population_std(values):
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / len(values)
    return math.sqrt(variance)


def make_example(abnormal):
    base = [0.0, 0.0, 9.80665]
    axes = [[], [], []]
    if abnormal:
        fault_axis = rng.randrange(3)
        amplitude = rng.uniform(1.0, 2.5)
        frequency = rng.uniform(3.0, 9.0)
        phase = rng.uniform(0.0, 2.0 * math.pi)
    else:
        fault_axis = -1
        amplitude = 0.0
        frequency = 0.0
        phase = 0.0

    noise_sigma = rng.uniform(0.04, 0.12)
    for i in range(WINDOW):
        wave = amplitude * math.sin(
            2.0 * math.pi * frequency * i / SAMPLE_RATE_HZ + phase
        )
        for axis in range(3):
            sample = base[axis] + rng.gauss(0.0, noise_sigma)
            if axis == fault_axis:
                sample += wave
            axes[axis].append(sample)

    return [population_std(axis) for axis in axes], 1 if abnormal else 0


data = [make_example(False) for _ in range(SAMPLES_PER_CLASS)]
data += [make_example(True) for _ in range(SAMPLES_PER_CLASS)]
rng.shuffle(data)
split = int(len(data) * 0.8)
train = data[:split]
test = data[split:]

means = [
    sum(row[0][axis] for row in train) / len(train)
    for axis in range(3)
]
scales = []
for axis in range(3):
    variance = sum((row[0][axis] - means[axis]) ** 2 for row in train) / len(train)
    scales.append(max(math.sqrt(variance), 1e-6))


def normalize(features):
    return [
        (features[axis] - means[axis]) / scales[axis]
        for axis in range(3)
    ]


weights = [0.0, 0.0, 0.0]
bias = 0.0
learning_rate = 0.08
regularization = 0.001

for _ in range(1800):
    gradient_weights = [0.0, 0.0, 0.0]
    gradient_bias = 0.0

    for features, label in train:
        x = normalize(features)
        score = bias + sum(weights[axis] * x[axis] for axis in range(3))
        score = max(-30.0, min(30.0, score))
        probability = 1.0 / (1.0 + math.exp(-score))
        error = probability - label
        gradient_bias += error
        for axis in range(3):
            gradient_weights[axis] += error * x[axis]

    count = float(len(train))
    bias -= learning_rate * gradient_bias / count
    for axis in range(3):
        weights[axis] -= learning_rate * (
            gradient_weights[axis] / count + regularization * weights[axis]
        )


def predict_probability(features):
    x = normalize(features)
    score = bias + sum(weights[axis] * x[axis] for axis in range(3))
    score = max(-30.0, min(30.0, score))
    return 1.0 / (1.0 + math.exp(-score))


true_positive = false_positive = true_negative = false_negative = 0
for features, label in test:
    predicted = 1 if predict_probability(features) >= 0.5 else 0
    if label and predicted:
        true_positive += 1
    elif label and not predicted:
        false_negative += 1
    elif predicted:
        false_positive += 1
    else:
        true_negative += 1

accuracy = (true_positive + true_negative) / len(test)
precision = true_positive / max(1, true_positive + false_positive)
recall = true_positive / max(1, true_positive + false_negative)
specificity = true_negative / max(1, true_negative + false_positive)
f1_score = 2 * precision * recall / max(1e-12, precision + recall)
header = f"""#ifndef TINY_ML_MODEL_H
#define TINY_ML_MODEL_H

#include <math.h>

// Generated by model/train_model.py from synthetic accelerometer windows.
// This is a tiny logistic-regression model, not a real motor-fault model.
namespace TinyMlModel {{
constexpr float kFeatureMean[3] = {{{means[0]:.9g}f, {means[1]:.9g}f, {means[2]:.9g}f}};
constexpr float kFeatureScale[3] = {{{scales[0]:.9g}f, {scales[1]:.9g}f, {scales[2]:.9g}f}};
constexpr float kWeights[3] = {{{weights[0]:.9g}f, {weights[1]:.9g}f, {weights[2]:.9g}f}};
constexpr float kBias = {bias:.9g}f;

inline float abnormalProbability(const float features[3]) {{
  float score = kBias;
  for (int i = 0; i < 3; ++i) {{
    score += kWeights[i] * ((features[i] - kFeatureMean[i]) / kFeatureScale[i]);
  }}
  score = fmaxf(-30.0f, fminf(30.0f, score));
  return 1.0f / (1.0f + expf(-score));
}}
}}  // namespace TinyMlModel

#endif  // TINY_ML_MODEL_H
"""
repository_root = Path(__file__).resolve().parents[1]
(repository_root / "TinyMlModel.h").write_text(header, encoding="utf-8", newline="\n")

evaluation = {
    "evaluation_type": "synthetic_holdout_only",
    "warning": "These generated patterns are not real motor-fault data or a measure of field performance.",
    "seed": SEED,
    "window_samples": WINDOW,
    "sample_rate_hz": SAMPLE_RATE_HZ,
    "samples_per_class": SAMPLES_PER_CLASS,
    "train_samples": len(train),
    "test_samples": len(test),
    "metrics": {
        "accuracy": round(accuracy, 4),
        "precision_abnormal": round(precision, 4),
        "recall_abnormal": round(recall, 4),
        "specificity_normal": round(specificity, 4),
        "f1_abnormal": round(f1_score, 4),
    },
    "confusion_matrix": {
        "labels": ["normal_motion", "abnormal_motion"],
        "rows": "actual",
        "columns": "predicted",
        "values": [[true_negative, false_positive], [false_negative, true_positive]],
        "counts": {
            "true_positive": true_positive,
            "false_positive": false_positive,
            "true_negative": true_negative,
            "false_negative": false_negative,
        },
    },
    "generated_header": "TinyMlModel.h",
}
evaluation_path = repository_root / "model" / "evaluation.json"
evaluation_path.write_text(
    json.dumps(evaluation, indent=2) + "\n", encoding="utf-8", newline="\n"
)
evaluation["evaluation_report"] = str(evaluation_path)
print(json.dumps(evaluation, indent=2))
