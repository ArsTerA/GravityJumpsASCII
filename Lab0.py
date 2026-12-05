import sys
import time
import os

# Платформозависимая настройка для неблокирующего ввода
if os.name == 'nt':
    import msvcrt
    import ctypes

    def get_key():
        if msvcrt.kbhit():
            return msvcrt.getwch()
        return None

    def enable_windows_vt():
        """Включает обработку ANSI/VT-последовательностей в консоли Windows."""
        k = ctypes.windll.kernel32
        h = k.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if not k.GetConsoleMode(h, ctypes.byref(mode)):
            return False
        # ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        return bool(k.SetConsoleMode(h, mode.value | 0x0004))
else:
    import termios
    import tty
    import select

    def get_key():
        if select.select([sys.stdin], [], [], 0)[0]:
            return sys.stdin.read(1)
        return None

    def enable_windows_vt():
        return False  # не нужна

    # Настройка терминала для неблокирующего чтения
    fd = sys.stdin.fileno()
    old_settings = termios.tcgetattr(fd)


class Physics:
    """Физическая модель точки с гравитацией и отскоком."""

    def __init__(self, height, width):
        self.height = height
        self.width = width

        self.y = 0.0
        self.vy = 0.0

        self.gravity_enabled = True
        self.g = 20.0
        self.bounce = 0.8
        self.time_scale = 1.0

        self.x = width // 2

    def reset(self):
        self.y = 0.0
        self.vy = 0.0

    def kick(self):
        self.vy = -8.0

    def step(self, dt):
        if self.gravity_enabled:
            self.vy += self.g * dt

        self.y += self.vy * dt

        if self.y > self.height - 1:
            self.y = self.height - 1
            self.vy = -self.vy * self.bounce
            if abs(self.vy) < 0.1:
                self.vy = 0.0

        if self.y < 0:
            self.y = 0
            self.vy = -self.vy * self.bounce


class Renderer:
    """Отрисовка поля в консоли без мерцания (перезапись кадра на месте)."""

    def __init__(self, physics):
        self.physics = physics
        self.width = physics.width
        self.height = physics.height

    def render(self, fps, running=True, gravity=True, time_scale=1.0):
        # Формируем кадр
        buf = [[' '] * self.width for _ in range(self.height)]

        py = int(round(self.physics.y))
        py = max(0, min(self.height - 1, py))
        px = self.physics.x
        if 0 <= px < self.width:
            buf[py][px] = 'O'

        bottom = ['-'] * self.width
        bottom[0] = '+'
        bottom[-1] = '+'

        lines = [''.join(row) for row in buf]
        lines.append(''.join(bottom))

        info = (f"y={self.physics.y:6.2f}  vy={self.physics.vy:7.2f}  "
                f"gravity={'ON ' if gravity else 'OFF'}  "
                f"speed=x{time_scale:.2f}  FPS={fps:.0f}")
        lines.append(info)
        lines.append("Space - подбросить | g - гравитация | +/- скорость | q - выход")

        frame = '\n'.join(lines)

        # 1) ставим курсор в левый верхний угол
        # 2) перезаписываем кадр поверх старого
        # 3) стираем только то, что ниже (на случай, если кадр стал короче)
        sys.stdout.write('\033[H')       # cursor home
        sys.stdout.write(frame)
        sys.stdout.write('\033[J')       # erase from cursor to end of screen
        sys.stdout.flush()


def main():
    WIDTH = 40
    HEIGHT = 20
    TARGET_FPS = 50
    FIXED_DT = 1.0 / 144.0

    # Включаем VT на Windows, чтобы работали \033[H, \033[J и скрытие курсора
    vt_enabled = enable_windows_vt()

    physics = Physics(HEIGHT, WIDTH)
    renderer = Renderer(physics)

    if os.name != 'nt':
        tty.setcbreak(fd)

    try:
        # Скрываем курсор и ОЧИЩАЕМ экран перед стартом
        if os.name != 'nt' or vt_enabled:
            sys.stdout.write('\033[?25l')  # скрыть курсор
            sys.stdout.write('\033[2J')    # очистить весь экран
            sys.stdout.write('\033[H')     # курсор в левый верхний угол
            sys.stdout.flush()

        last_time = time.perf_counter()
        acc = 0.0
        fps_counter = 0
        fps_time = last_time
        current_fps = 0.0
        running = True

        # Первый кадр — чтобы не мигало с пустого экрана при старте
        renderer.render(current_fps, running,
                        physics.gravity_enabled, physics.time_scale)

        while running:
            now = time.perf_counter()
            frame_dt = now - last_time
            last_time = now
            if frame_dt > 0.25:
                frame_dt = 0.25

            frame_duration = 1.0 / TARGET_FPS
            if frame_dt < frame_duration:
                time.sleep(frame_duration - frame_dt)
                now = time.perf_counter()
                frame_dt = now - last_time
                last_time = now

            key = get_key()
            if key is not None:
                if key == 'q':
                    running = False
                elif key == ' ':
                    physics.kick()
                elif key == 'g':
                    physics.gravity_enabled = not physics.gravity_enabled
                elif key in ('+', '='):
                    physics.time_scale = min(5.0, physics.time_scale + 0.25)
                elif key in ('-', '_'):
                    physics.time_scale = max(0.1, physics.time_scale - 0.25)

            acc += frame_dt * physics.time_scale
            while acc >= FIXED_DT:
                physics.step(FIXED_DT)
                acc -= FIXED_DT

            fps_counter += 1
            if now - fps_time >= 0.5:
                current_fps = fps_counter / (now - fps_time)
                fps_counter = 0
                fps_time = now

            renderer.render(current_fps, running,
                            physics.gravity_enabled, physics.time_scale)

    finally:
        # Возвращаем курсор и ОЧИЩАЕМ экран после выхода
        if os.name != 'nt' or vt_enabled:
            sys.stdout.write('\033[?25h')  # вернуть курсор
            sys.stdout.write('\033[2J')    # очистить экран
            sys.stdout.write('\033[H')     # курсор в начало
            sys.stdout.flush()

        if os.name != 'nt':
            termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)


if __name__ == '__main__':
    main()