"""The one program Strat2Task starts: pdftotext, when the machine already has it, to read a PDF's text.

No shell, no argument taken from the file or its name, the file on standard input and the text on standard output; it is
stopped when it takes too long or writes too much. It is not a dependency: without it a person converts the PDF.
"""

import os
import shutil
import subprocess
import tempfile
import time

from .model import Refused

TIMEOUT = 60                # seconds


def text(data, cap):
    """What pdftotext makes of these bytes, with a form feed after each page; at most cap bytes."""
    program = shutil.which("pdftotext")
    if program is None or not os.path.isabs(program):
        raise Refused("pdftotext is not on this machine, so a PDF is not read: convert it to a text file yourself "
                      "and take that in")
    with tempfile.TemporaryFile() as given, tempfile.TemporaryFile() as written:
        given.write(data)
        given.seek(0)
        try:
            running = subprocess.Popen([program, "-enc", "UTF-8", "-", "-"], stdin=given, stdout=written,
                                       stderr=subprocess.DEVNULL, shell=False)
        except OSError as error:
            raise Refused(f"pdftotext could not be started ({error.strerror})") from None
        over, stop = None, time.monotonic() + TIMEOUT
        with running:
            try:
                while over is None and running.poll() is None:
                    if os.fstat(written.fileno()).st_size > cap:
                        over = f"its text is over {cap} bytes"
                    elif time.monotonic() > stop:
                        over = f"pdftotext took over {TIMEOUT} seconds and was stopped"
                    else:
                        time.sleep(0.02)
            finally:
                if running.poll() is None:
                    running.kill()
        if over is None and os.fstat(written.fileno()).st_size > cap:
            over = f"its text is over {cap} bytes"
        if over:
            raise Refused(over)
        if running.returncode != 0:
            raise Refused("pdftotext could not read it (damaged, or protected by a password)")
        written.seek(0)
        return written.read(cap).decode("utf-8", "replace")
