# Synthetic Paper: Quadratic Minimization by Fixed-Step Gradient Descent

## Abstract

We study a one-dimensional quadratic minimization problem and report the final
loss and accuracy after a fixed number of gradient-descent steps. This paper
excerpt is synthetic and was written only to exercise the reproduction workflow.

## Method

We minimize f(w) = 0.5 * (w - 2)^2 by gradient descent. The learning rate is
**0.1**, the number of steps is **8**, and the random seed is **42**. The
initial point is 0.5 plus a small seed-dependent offset. The implementation is
expected to run with float64 arithmetic on Python 3.

## Results

Table 1 reports the final loss and accuracy after 8 steps. The final loss is
**0.0316** and accuracy is **0.934**. Tolerances are declared in the task case
file before running any candidate method: absolute tolerance 0.005 for
final_loss and relative tolerance 1% for accuracy.

## Availability

The original author code and data repository are not available in this package;
the two candidate implementations are organizer-synthesized alternatives. This
is a limitation for attribution, not a reason to skip running the candidates.
