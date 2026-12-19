#!/usr/bin/env python3
"""Synthetic candidate method A (organizer-style demo, NOT original author code).

Minimizes the 1-D quadratic f(w)=0.5*(w-2)^2 by gradient descent with a fixed
learning rate, reporting final_loss and accuracy.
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
    ap.add_argument("--lr", type=float, default=0.1)
    ap.add_argument("--steps", type=int, default=8)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    loss, acc = run(args.lr, args.steps, args.seed)
    print(json.dumps({"final_loss": round(loss, 9), "accuracy": round(acc, 9)}))


if __name__ == "__main__":
    main()
