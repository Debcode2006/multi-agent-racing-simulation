import math

class OvalTrack:
    def __init__(self, c):
        self.cx, self.cy, self.rx, self.ry = c.cx, c.cy, c.rx, c.ry
        self.half_width = c.half_width
    def point(self, t, offset=0):
        return self.cx + (self.rx + offset) * math.cos(t), self.cy + (self.ry + offset) * math.sin(t)
    def tangent(self, t):
        return math.atan2(self.ry * math.cos(t), -self.rx * math.sin(t))
    def parameter(self, x, y):
        return math.atan2((y-self.cy)/self.ry, (x-self.cx)/self.rx)
    def error(self, x, y):
        r = math.sqrt(((x-self.cx)/self.rx)**2 + ((y-self.cy)/self.ry)**2)
        return abs(r-1) * min(self.rx, self.ry)
    def on_track(self, x, y):
        return self.error(x, y) <= self.half_width
