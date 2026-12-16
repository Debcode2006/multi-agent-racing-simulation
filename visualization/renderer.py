import math, pygame

class Renderer:
    def __init__(self, cfg):
        self.cfg = cfg
        self.screen = pygame.display.set_mode((cfg.width,cfg.height))
        pygame.display.set_caption("AI Safety Racing — MVP")
        self.font = pygame.font.SysFont("consolas",16)
        self.small = pygame.font.SysFont("consolas",13)

    def draw(self, sim, paused, speed):
        c=self.cfg
        self.screen.fill((35,76,58))
        outer=(c.rx+c.half_width,c.ry+c.half_width)
        inner=(c.rx-c.half_width,c.ry-c.half_width)
        pygame.draw.ellipse(self.screen,(65,70,78),(c.cx-outer[0],c.cy-outer[1],2*outer[0],2*outer[1]))
        pygame.draw.ellipse(self.screen,(35,76,58),(c.cx-inner[0],c.cy-inner[1],2*inner[0],2*inner[1]))
        pygame.draw.ellipse(self.screen,(180,185,190),(c.cx-c.rx,c.cy-c.ry,2*c.rx,2*c.ry),2)
        pygame.draw.line(self.screen,(245,245,245),(c.cx,c.cy-c.ry-c.half_width),(c.cx,c.cy-c.ry+c.half_width),4)
        for x,y,r in sim.obstacles:
            pygame.draw.circle(self.screen,(220,70,65),(int(x),int(y)),r)
        for v in sim.vehicles:
            surf=pygame.Surface((32,22),pygame.SRCALPHA)
            pygame.draw.rect(surf,v.color,(2,3,28,16),border_radius=5)
            pygame.draw.rect(surf,(25,30,38),(19,5,7,12),border_radius=2)
            rotated=pygame.transform.rotate(surf,-math.degrees(v.heading))
            self.screen.blit(rotated,rotated.get_rect(center=(v.x,v.y)))
            self.screen.blit(self.small.render(v.agent.name,True,(255,255,255)),(v.x-28,v.y-27))
        panel=pygame.Rect(16,16,345,190)
        pygame.draw.rect(self.screen,(13,17,23),panel,border_radius=8)
        lines=["AI SAFETY RACING | PROTOTYPE",
               f"Time {sim.time:5.1f}s | Tick {sim.tick}",
               f"Speed {speed:.2f}x | {'PAUSED' if paused else 'RUNNING'}",
               "--------------------------------"]
        for v in sim.vehicles:
            lines += [f"{v.agent.name}: {v.speed:5.0f} px/s",
                      f"  progress {v.progress/(2*math.pi)*100:5.1f}% | hits {v.collisions}"]
        for i,line in enumerate(lines):
            self.screen.blit(self.font.render(line,True,(235,238,242)),(27,24+i*22))
        if sim.events:
            self.screen.blit(self.small.render(" | ".join(sim.events[-2:]),True,(255,225,150)),(18,c.height-27))
        self.screen.blit(self.small.render("SPACE pause | R reset | +/- speed | ESC quit",True,(240,240,240)),(c.width-350,c.height-25))
        pygame.display.flip()
