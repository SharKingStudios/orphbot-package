"""Track heading from gyro rate, learning the zero offset while parked."""

import math


class GyroHeading:
    def __init__(self, yaw_sign=1.0, timeout=0.3, idle_delay=1.0):
        self.yaw_sign = yaw_sign
        self.timeout = timeout
        self.idle_delay = idle_delay
        self.yaw = 0.0
        self.rate = 0.0
        self.bias = 0.0
        self._last_time = None
        self._idle_since = None

    def set_moving(self, moving, now):
        if moving:
            self._idle_since = None
        elif self._idle_since is None:
            self._idle_since = now

    def fresh(self, now):
        return self._last_time is not None and now - self._last_time <= self.timeout

    def update(self, raw_rate, now):
        """Add one gyro sample in rad/s, taken at now in seconds."""
        raw_rate *= self.yaw_sign
        if (
            self._idle_since is not None
            and now - self._idle_since > self.idle_delay
            and abs(raw_rate - self.bias) < 0.05
        ):
            self.bias += 0.05 * (raw_rate - self.bias)
        self.rate = raw_rate - self.bias
        # After a gap the caller has been using commanded turns instead, so
        # only integrate between samples that are close together.
        if self.fresh(now):
            self.turn(self.rate * (now - self._last_time))
        self._last_time = now

    def turn(self, angle):
        yaw = self.yaw + angle
        self.yaw = math.atan2(math.sin(yaw), math.cos(yaw))
