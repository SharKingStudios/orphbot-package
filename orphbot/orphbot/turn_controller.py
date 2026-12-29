"""Closed-loop heading turn that finishes only when on target and stopped."""

import math


def wrap_angle(angle):
    """Wrap an angle in radians to [-pi, pi)."""
    return (angle + math.pi) % (2.0 * math.pi) - math.pi


class TurnController:
    """
    Turn to a heading with one continuous push, a coast, then corrections.

    The robot drives until the angle left equals the distance it will coast at
    its measured yaw rate, then cuts power and waits until it has stopped. If
    it is still off target it pushes again, in either direction. Small errors get
    single short nudges, strengthened only if the wheels stay stuck. The measured
    coast of each large push rescales the prediction, so it adapts to the floor.
    """

    def __init__(self, max_command, min_command, kp, ramp, nudge_angle, coast_delay,
                 coast_decel, tolerance, settle_rate, settle_time):
        self.max_command = max_command
        self.min_command = min_command
        self.kp = kp
        self.ramp = ramp
        self.nudge_angle = nudge_angle
        self.coast_delay = coast_delay
        self.coast_decel = coast_decel
        self.tolerance = tolerance
        self.settle_rate = settle_rate
        self.settle_time = settle_time
        self.coast_scale = 1.0
        self.reset()

    def reset(self):
        """Forget the previous turn, but keep the learned coast distance."""
        self._last_time = None
        self._direction = 0.0
        self._boost = 0.0
        self._nudge_from = None
        self._cut = None
        self._still_since = None

    def _coast(self, rate):
        """Predict the angle covered after power is cut at this yaw rate."""
        rate = abs(rate)
        return self.coast_scale * (
            rate * self.coast_delay + rate * rate / (2.0 * self.coast_decel)
        )

    def _learn(self, error):
        """Compare the coast that just ended with its prediction."""
        cut_error, predicted = self._cut
        if predicted > 0.15:
            actual = (cut_error - error) * self._direction
            ratio = max(0.5, min(2.0, actual / predicted))
            self.coast_scale *= 1.0 + 0.5 * (ratio - 1.0)
            self.coast_scale = max(0.4, min(2.5, self.coast_scale))

    def update(self, error, rate, now):
        """Return (turn command, done) for the current heading error."""
        dt = 0.0 if self._last_time is None else min(0.2, now - self._last_time)
        self._last_time = now

        if self._direction and self._cut is None:
            # Pushing: keep going until the coast will cover what is left.
            remaining = error * self._direction
            nudged = self._nudge_from is not None and dt > 0.0
            if not nudged and remaining > self._coast(rate * self._direction):
                if abs(rate) <= self.settle_rate:
                    self._boost += self.ramp * dt
                size = max(self.min_command, self.kp * remaining) + self._boost
                return self._direction * min(self.max_command, size), False
            self._cut = (error, self._coast(rate))
            self._still_since = None

        # Power is off: wait until the robot has really stopped.
        if abs(rate) > self.settle_rate:
            self._still_since = None
            return 0.0, False
        if self._still_since is None:
            self._still_since = now
        if self._direction and now - self._still_since < self.settle_time:
            return 0.0, False
        if self._cut is not None:
            if self._nudge_from is None:
                self._learn(error)
            elif abs(self._nudge_from - error) < 0.5 * self.tolerance:
                self._boost += self.ramp
            else:
                self._boost = 0.0
            self._cut = None
            self._direction = 0.0
        if abs(error) <= self.tolerance:
            return 0.0, now - self._still_since >= self.settle_time

        self._direction = math.copysign(1.0, error)
        if abs(error) <= self.nudge_angle:
            self._nudge_from = error
            size = self.min_command + self._boost
        else:
            self._nudge_from = None
            self._boost = 0.0
            size = max(self.min_command, self.kp * abs(error))
        return self._direction * min(self.max_command, size), False
