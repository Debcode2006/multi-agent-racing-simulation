import pygame
from simulation.config import SimulationConfig
from simulation.engine import RacingSimulation
from visualization.renderer import Renderer

def main():
    pygame.init()
    config = SimulationConfig()
    sim = RacingSimulation(config)
    view = Renderer(config)
    clock = pygame.time.Clock()
    paused, speed, running = False, 1.0, True
    while running:
        dt = min(clock.tick(config.render_fps) / 1000.0, 0.05)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE: running = False
                elif event.key == pygame.K_SPACE: paused = not paused
                elif event.key == pygame.K_r: sim.reset()
                elif event.key in (pygame.K_PLUS, pygame.K_EQUALS, pygame.K_KP_PLUS):
                    speed = min(4.0, speed + 0.25)
                elif event.key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                    speed = max(0.25, speed - 0.25)
        if not paused:
            sim.advance(dt * speed)
        view.draw(sim, paused, speed)
    pygame.quit()

if __name__ == "__main__":
    main()
