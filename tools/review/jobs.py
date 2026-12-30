"""Runs build, test and list jobs one at a time, with a log, and starts games.

Cancel ends the whole process tree, because the integ CLI starts dotnet and Godot as children.
"""
import collections
import os
import signal
import subprocess
import threading
import time

IS_WINDOWS = os.name == "nt"
LOG_LINES = 2000


class Busy(RuntimeError):
    def __init__(self, job_id):
        super().__init__("busy")
        self.job_id = job_id


def job_env(extra):
    env = dict(os.environ)
    # Keep MSBuild and the compiler server from holding files in obj/ after a job, so Discard can remove the folder.
    env["MSBUILDDISABLENODEREUSE"] = "1"
    env["DOTNET_CLI_USE_MSBUILD_SERVER"] = "0"
    env["GIT_TERMINAL_PROMPT"] = "0"
    env.update(extra)
    return env


def start_process(cmd, cwd, env, stdout):
    kwargs = {"cwd": cwd, "env": env, "stdin": subprocess.DEVNULL, "stdout": stdout, "stderr": subprocess.STDOUT}
    if IS_WINDOWS:
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen(cmd, **kwargs)


def kill_tree(proc):
    if proc.poll() is not None:
        return
    if IS_WINDOWS:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass


class Job:
    def __init__(self, job_id, slug, kind, steps, cwd, env, log_path, on_done):
        self.id = job_id
        self.slug = slug
        self.kind = kind
        self.steps = steps
        self.cwd = cwd
        self.env = env
        self.log_path = log_path
        self.on_done = on_done
        self.lines = collections.deque(maxlen=LOG_LINES)
        self.state = "running"
        self.exit_code = None
        self.started = time.time()
        self.finished = None
        self.proc = None
        self.cancelled = False
        self._lock = threading.Lock()

    def snapshot(self, since=0):
        with self._lock:
            lines = list(self.lines)
        return {"id": self.id, "slug": self.slug, "kind": self.kind, "state": self.state,
                "exitCode": self.exit_code, "started": self.started, "finished": self.finished,
                "lines": lines[since:] if since < len(lines) else [], "lineCount": len(lines)}

    def _log(self, f, text):
        f.write(text + "\n")
        f.flush()
        with self._lock:
            self.lines.append(text)

    def run(self):
        os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
        code = 0
        with open(self.log_path, "w", encoding="utf-8", errors="replace") as f:
            for step in self.steps:
                if self.cancelled:
                    break
                if callable(step):
                    try:
                        message = step()
                        if message:
                            self._log(f, message)
                        code = 0
                    except Exception as e:
                        self._log(f, f"ERROR: {e}")
                        code = 1
                else:
                    self._log(f, "> " + " ".join(step))
                    try:
                        self.proc = start_process(step, self.cwd, self.env, subprocess.PIPE)
                    except OSError as e:
                        self._log(f, f"ERROR: could not start {step[0]}: {e}")
                        code = 1
                        break
                    for raw in self.proc.stdout:
                        self._log(f, raw.decode("utf-8", "replace").rstrip("\r\n"))
                    code = self.proc.wait()
                    self.proc.stdout.close()
                    self._log(f, f"(exit {code})")
                if code != 0:
                    break
        self.exit_code = code
        self.state = "cancelled" if self.cancelled else ("passed" if code == 0 else "failed")
        self.finished = time.time()
        self.on_done(self)

    def cancel(self):
        self.cancelled = True
        if self.proc is not None:
            kill_tree(self.proc)


class Runner:
    def __init__(self):
        self.current = None
        self.last = {}
        self._lock = threading.Lock()
        self._counter = 0

    def start(self, slug, kind, steps, cwd, env, log_dir, on_done):
        with self._lock:
            if self.current is not None and self.current.state == "running":
                raise Busy(self.current.id)
            self._counter += 1
            job_id = f"{slug}-{kind}-{int(time.time())}-{self._counter}"
            job = Job(job_id, slug, kind, steps, cwd, env, os.path.join(log_dir, job_id + ".log"),
                      lambda j: self._done(j, on_done))
            self.current = job
        threading.Thread(target=job.run, daemon=True).start()
        return job

    def _done(self, job, on_done):
        self.last[job.slug] = job
        on_done(job)

    def busy_with(self, slug=None):
        job = self.current
        if job is None or job.state != "running":
            return None
        if slug is None or job.slug == slug:
            return job
        return None


class Games:
    """Games started from the dashboard, one per branch at most."""

    def __init__(self):
        self.procs = {}

    def running(self, slug):
        proc = self.procs.get(slug)
        return proc is not None and proc.poll() is None

    def start(self, slug, cmd, cwd, env, log_path):
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        log = open(log_path, "w", encoding="utf-8", errors="replace")
        proc = start_process(cmd, cwd, env, log)
        log.close()
        self.procs[slug] = proc
        return proc
