import os
import shutil
import subprocess
import time

from PySide6.QtCore import QObject, Signal, Slot


def speak(text):
    if not text.strip():
        return
    command = shutil.which("say") or shutil.which("espeak")
    if not command:
        raise RuntimeError("Install a system speech voice (macOS say or espeak).")
    if command.endswith("/say"):
        args = [command, "-v", os.getenv("AXIS_VOICE", "Daniel"), "-r", "170"]
    else:
        args = [command, "-s", "165", "-v", "en-gb"]
    subprocess.Popen([*args, text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Listener(QObject):
    finished = Signal(str, str)

    @Slot()
    def listen(self):
        try:
            import numpy as np
            import speech_recognition as sr
            import sounddevice as sd
            recognizer = sr.Recognizer()
            chunks = []
            started = None
            quiet_since = None
            began = time.monotonic()
            with sd.RawInputStream(samplerate=16000, channels=1, dtype="int16", blocksize=4000) as stream:
                while time.monotonic() - began < 5 or started is not None:
                    chunk, _ = stream.read(4000)
                    level = np.sqrt(np.mean(np.frombuffer(chunk, dtype=np.int16).astype(np.float32) ** 2))
                    now = time.monotonic()
                    if level > 300:
                        started = started or now
                        quiet_since = None
                    elif started is not None:
                        quiet_since = quiet_since or now
                    if started is not None:
                        chunks.append(chunk)
                        if (quiet_since is not None and now - quiet_since > 0.9) or now - started > 12:
                            break
            if started is None:
                raise RuntimeError("No speech detected. Try again closer to the microphone.")
            audio = sr.AudioData(b"".join(chunks), 16000, 2)
            self.finished.emit(recognizer.recognize_google(audio), "")
        except Exception as exc:
            self.finished.emit("", str(exc))
