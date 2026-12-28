"""Reads the desktop notifications as they pass, and turns them into something to say. Nothing is stored."""
import html, json, re, subprocess, threading, time

CHATS = ("telegram", "signal", "discord", "whatsapp", "viber", "element", "slack", "vesktop")
RULE = "type='method_call',interface='org.freedesktop.Notifications',member='Notify'"


def clean(text, limit):
    text = html.unescape(re.sub(r"<[^>]*>", " ", text))
    text = re.sub(r"https?://\S+|www\.\S+", " посилання ", text)
    text = re.sub(r"\d(?:[\s-]?\d){3,}", " код ", text)            # one-time codes and card numbers are nobody's business
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0]


def phrase(app, title, body, whole):
    title = clean(title, 60)
    chat = any(c in app.lower() for c in CHATS)
    said = f"Тобі пише {title}" if chat and title else title or clean(app, 30)
    if whole and body:
        said += ". " + clean(body, 160)
    return said


def quiet_hours(now, start, end):
    """All three "HH:MM"; the span may go over midnight."""
    return start <= now < end if start <= end else now >= start or now < end


class Notices:
    def __init__(self, say):
        self.say, self.proc, self.whole, self.quiet, self.recent = say, None, False, ("22:00", "09:00"), {}

    def set(self, on, whole, quiet):
        self.whole, self.quiet = whole, quiet
        if on and not self.proc:
            self.proc = subprocess.Popen(["busctl", "--user", "monitor", "--json=short", "--match", RULE],
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            threading.Thread(target=self.listen, args=(self.proc,), daemon=True).start()
        elif not on and self.proc:
            self.proc.terminate()
            self.proc = None

    def alive(self):
        return bool(self.proc) and self.proc.poll() is None

    def listen(self, proc):
        for row in proc.stdout:
            try:
                message = json.loads(row)
                if message.get("member") != "Notify":
                    continue
                app, _, _, title, body = message["payload"]["data"][:5]
                said = phrase(str(app), str(title), str(body), self.whole)
            except (ValueError, KeyError, TypeError):
                continue
            now = time.monotonic()
            self.recent = {k: t for k, t in self.recent.items() if now - t < 15}
            if not said or said in self.recent or quiet_hours(time.strftime("%H:%M"), *self.quiet):
                continue
            self.recent[said] = now
            self.say(said)
        proc.wait()
