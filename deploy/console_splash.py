#!/usr/bin/env python3
"""Early in boot (pi-frame-splash.service, before drivers load): switch the
screen to graphics mode so no more console text appears, and redraw the Pi
Frame splash cleanly over anything the kernel printed in the first seconds.
The frame itself takes over the screen about 15 seconds later."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SPLASH = Path("/usr/share/pi-photoframe/splash.png")


def allow_frame(tty: str = "/dev/tty1") -> bool:
    """Put the console's standard permissions back (owner root, group tty may
    write), so the frame (in the tty group) can keep it in graphics mode too.
    Something (e.g. a login prompt that ran on it before) can leave it root-only."""
    import grp
    import os

    try:
        os.chown(tty, 0, grp.getgrnam("tty").gr_gid)
        os.chmod(tty, 0o620)
        return True
    except (OSError, KeyError):
        return False


def put_on_screen(fb: str = "/dev/fb0") -> bool:
    """Have the screen driver show its framebuffer. When vc4 takes over from the
    firmware's framebuffer, its own isn't on screen until something sets its mode,
    normally the text console, which we've switched off: so the splash would be
    drawn into a picture nobody sees. Setting the framebuffer's current mode
    again (forced) puts it on screen. Harmless if it's already showing, and on
    the firmware's framebuffer (which refuses it)."""
    import fcntl
    import os

    FBIOGET_VSCREENINFO, FBIOPUT_VSCREENINFO = 0x4600, 0x4601
    ACTIVATE, FB_ACTIVATE_FORCE = 84, 128  # offset of `activate` in fb_var_screeninfo
    try:
        fd = os.open(fb, os.O_RDWR)
    except OSError:
        return False
    try:
        var = bytearray(160)
        fcntl.ioctl(fd, FBIOGET_VSCREENINFO, var)
        var[ACTIVATE:ACTIVATE + 4] = (FB_ACTIVATE_FORCE).to_bytes(4, "little")
        fcntl.ioctl(fd, FBIOPUT_VSCREENINFO, var)
        return True
    except OSError:
        return False
    finally:
        os.close(fd)


def main(fb: str = "/dev/fb0", splash: Path = SPLASH, geometry=None, tty: str = "/dev/tty1") -> int:
    from photoframe import console

    console.set_graphics(True)  # from now on, no console text on screen
    allow_frame(tty)
    # Never wait for the screen: this runs before udev loads drivers, so on a
    # setup where the screen's driver comes from udev, waiting would deadlock
    # the boot. The screen's driver is normally already loaded (from the
    # initramfs); if not, just leave the kernel's logo as it is.
    if not Path(fb).exists() or not splash.exists():
        return 0
    if geometry is None:
        put_on_screen(fb)
    from PIL import Image

    from photoframe.display import FramebufferDisplay

    disp = FramebufferDisplay(fb, geometry)
    img = Image.open(splash).convert("RGB")
    if img.size != disp.size:
        # made for another screen size (the remake runs later this boot):
        # shrink or grow to fit without stretching, centred on black
        from PIL import ImageOps

        img = ImageOps.pad(img, disp.size, Image.BILINEAR, color=(0, 0, 0))
    disp.show(img)
    return 0


def after_driver(name: str = "/sys/class/graphics/fb0/name", wait: float = 20.0, poll: float = 0.2,
                 draw=None, sleep=None, clock=None) -> int:
    """Draw the splash again once the screen's own driver has taken over.
    Early in boot the screen is the firmware's simple framebuffer (1920x1080);
    a few seconds later the screen driver (vc4) replaces it with its own, which
    starts black, and switches the screen to its proper resolution. main() can
    run either side of that moment, so this waits for it (in its own service,
    pi-frame-splash-late, holding nothing else up), puts the driver's framebuffer
    on screen (see put_on_screen) and draws the splash then."""
    import time

    draw = draw or main
    sleep = sleep or time.sleep
    clock = clock or time.monotonic

    def driver() -> str:
        try:
            return Path(name).read_text().strip()
        except OSError:
            return ""

    end = clock() + wait
    while clock() < end:
        if "drm" in driver():  # e.g. vc4drmfb: the screen driver's own framebuffer
            sleep(0.5)  # let it finish setting the screen up
            return draw()
        sleep(poll)
    return 0  # never took over (no screen driver): the first drawing stands


if __name__ == "__main__":
    if sys.argv[1:] == ["--after-driver"]:
        sys.exit(after_driver())
    sys.exit(main())
