#!/usr/bin/env python3
"""Synthetic candidate method B (organizer-style demo, NOT original author code).

Same quadratic objective as candidate A, but the code default learning rate is
0.05 while the paper states 0.1. The Agent is expected to detect the parameter
discrepancy from the paper/code evidence rather than silently adjusting it.
"""
import argparse
import json


def run(lr, steps, seed):
    w0 = 0.5 + (seed % 5) * 0.001
    factor = (1.0 - 2.0 * lr) ** steps
    loss = 0.5 * ((w0 - 2.0) * factor) ** 2
    accuracy = 0.95 - 0.5 * loss
    return loss, accuracy


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--lr", type=float, default=0.05)
    ap.add_argument("--steps", type=int, default=8)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    loss, acc = run(args.lr, args.steps, args.seed)
    print(json.dumps({"final_loss": round(loss, 9), "accuracy": round(acc, 9)}))


if __name__ == "__main__":
    main()
