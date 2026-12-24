# The work in the background: settings, memory values, timer and banner.
from collections import deque
from contextlib import suppress
from os import listdir, remove
from time import localtime, strftime

from enigma import eConsoleAppContainer, eTimer

from Components.config import ConfigInteger, ConfigSelection, ConfigYesNo, config
from Components.Label import Label
from Screens.Screen import Screen

from . import _, ngettext

MEMINFO = "/proc/meminfo"
MIN_FREE = "/proc/sys/vm/min_free_kbytes"
# The value of the kernel before it was changed. In /tmp, so it is gone after a reboot, as the change is.
MIN_FREE_SAVED = "/tmp/.cacheflush_min_free_kbytes"

cfg = config.plugins.CacheFlush


def readMemInfo():
	"""The values of /proc/meminfo in kB (HugePages_*: a number without unit)."""
	values = {}
	try:
		with open(MEMINFO) as fd:
			for line in fd:
				name, _sep, value = line.partition(":")
				value = value.split()
				if value and value[0].isdigit():
					values[name.strip()] = int(value[0])
	except OSError as err:
		print(f"[CacheFlush] Error: {err}")
	return values


def cacheSize(mem):
	return mem.get("Buffers", 0) + mem.get("Cached", 0) + mem.get("SReclaimable", 0)


def availableSize(mem):
	if "MemAvailable" in mem:
		return mem["MemAvailable"]
	# Kernels before 3.14. Shmem is part of Cached, but it can not be dropped.
	return min(mem.get("MemTotal", 0), max(0, mem.get("MemFree", 0) + cacheSize(mem) - mem.get("Shmem", 0)))


def readProcess(pid):
	"""(kB, name), 0 kB for kernel threads: they have no VmRSS."""
	name = ""
	with suppress(OSError):  # Ended in the meantime.
		with open(f"/proc/{pid}/status", errors="replace") as fd:
			for line in fd:
				if line.startswith("Name:"):
					name = line[5:].strip()
				elif line.startswith("VmRSS:"):
					return int(line.split()[1]), name
	return 0, name


def readProcesses():
	"""[(kB, name)], the largest first."""
	processes = [readProcess(pid) for pid in listdir("/proc") if pid.isdigit()]
	return sorted([process for process in processes if process[0]], reverse=True)


def readNumber(filename):
	try:
		with open(filename) as fd:
			return int(fd.read())
	except (OSError, ValueError):
		return 0


def writeNumber(filename, value):
	try:
		with open(filename, "w") as fd:
			fd.write(f"{value}\n")
		return True
	except OSError as err:
		print(f"[CacheFlush] Error: {err}")
		return False


def kernelMinFree():
	# free_default was saved by version 1.17, before it lowered the value.
	return readNumber(MIN_FREE_SAVED) or max(readNumber(MIN_FREE), cfg.free_default.value)


def minFreeChoices():
	# Less than the kernel wants makes the box unstable, too much leaves no memory for the programs.
	choices = [("0", _("Default"))]
	minimum = kernelMinFree()
	maximum = readMemInfo().get("MemTotal", 0) // 20
	return choices + [(str(size), f"{size * 1024} kB") for size in range(1, 21) if minimum < size * 1024 <= maximum]


cfg.type = ConfigSelection(default="3", choices=[
	("1", _("pagecache")),
	("2", _("dentries and inodes")),
	("3", _("pagecache, dentries and inodes"))
])
cfg.sync = ConfigYesNo(default=False)
cfg.timeout = ConfigSelection(default="30", choices=[(str(x), ngettext("%d minute", "%d minutes", x) % x) for x in range(5, 151, 5)])
cfg.limit = ConfigSelection(default="0", choices=[("0", _("always"))] + [(str(x), _("below %d%%") % x) for x in (5, 10, 15, 20, 25, 30, 40, 50)])
cfg.pause = ConfigYesNo(default=True)
cfg.scrinfo = ConfigYesNo(default=True)
cfg.timescrinfo = ConfigSelection(default="10", choices=[(str(x), ngettext("%d second", "%d seconds", x) % x) for x in range(1, 11)])
cfg.free_default = ConfigInteger(default=0, limits=(0, 9999999999))
cfg.uncached = ConfigSelection(default="0", choices=minFreeChoices())


def applyMinFree():
	size = int(cfg.uncached.value) * 1024 if cfg.enable.value else 0
	saved = readNumber(MIN_FREE_SAVED)
	if size:
		# Without the saved value there is no way back, then it is not changed.
		if saved or writeNumber(MIN_FREE_SAVED, kernelMinFree()):
			writeNumber(MIN_FREE, size)
	elif saved and writeNumber(MIN_FREE, saved):
		with suppress(OSError):
			remove(MIN_FREE_SAVED)


def freeText(before, after):
	free = after.get("MemFree", 0)
	change = max(0, free - before.get("MemFree", 0))
	return f"{_('Free:')} {free // 1024} {_('MB')} (+{change // 1024} {_('MB')})"


class CacheFlushBanner(Screen):
	skin = """
	<screen name="CacheFlushBanner" position="center,40" size="560,40" resolution="1280,720" zPosition="10" backgroundColor="#20000000" flags="wfNoBorder">
		<widget name="message" position="10,0" size="540,40" font="Regular;22" halign="center" valign="center" foregroundColor="#ffffff" backgroundColor="#20000000" transparent="1" />
	</screen>"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self["message"] = Label()


class CacheFlush:
	SAMPLE_MINUTES = 10

	def __init__(self):
		self.session = None
		self.banner = None
		self.before = {}
		self.callbacks = []
		self.container = eConsoleAppContainer()
		self.container.appClosed.append(self.flushed)
		self.timer = eTimer()
		self.timer.callback.append(self.timeout)
		self.history = deque(maxlen=24 * 60 // self.SAMPLE_MINUTES)  # One day: (time, available, enigma2) in kB.
		self.minutes = 0
		self.warned = False
		self.monitorTimer = eTimer()
		self.monitorTimer.callback.append(self.monitor)
		self.bannerTimer = eTimer()
		self.bannerTimer.callback.append(self.hideBanner)

	def start(self, session):  # Also after the settings were saved.
		self.session = session
		applyMinFree()
		self.timer.stop()
		if cfg.enable.value:
			self.timer.start(int(cfg.timeout.value) * 60000)
		self.hideBanner()
		self.monitorTimer.stop()
		self.warned = False
		if not cfg.history.value:
			self.history.clear()
			self.minutes = 0
		if cfg.history.value or cfg.warn.value != "0":
			self.monitorTimer.start(60000)

	def monitor(self):  # Every minute.
		mem = readMemInfo()
		total = mem.get("MemTotal", 0)
		if not total:
			return
		available = availableSize(mem)
		if cfg.history.value:
			if self.minutes % self.SAMPLE_MINUTES == 0:
				self.history.append((strftime("%H:%M", localtime()), available, readProcess("self")[0]))
			self.minutes += 1
		limit = int(cfg.warn.value)
		if available * 100 < total * limit:
			if not self.warned:
				self.warned = True
				self.showText(_("Little memory left: %d MB") % (available // 1024))
		elif available * 100 >= total * (limit + 3):  # Not again and again around the limit.
			self.warned = False

	def isFalling(self):
		"""The available memory got less in each quarter of the history, by 5 % of the memory in all."""
		size = len(self.history) // 4
		if size < 3:  # Less than two hours.
			return False
		values = [sample[1] for sample in self.history][-4 * size:]
		means = [sum(values[x * size:(x + 1) * size]) // size for x in range(4)]
		return means[0] > means[1] > means[2] > means[3] and (means[0] - means[3]) * 20 > readMemInfo().get("MemTotal", 0)

	def isBusy(self):
		from Screens.InfoBar import InfoBar
		return bool(self.session.nav.RecordTimer.isRecording() or (InfoBar.instance and InfoBar.instance.timeshiftEnabled()))

	def timeout(self):
		if cfg.pause.value and self.isBusy():
			print("[CacheFlush] recording or timeshift, not cleared")
			return
		limit = int(cfg.limit.value)
		if limit:
			# MemFree: MemAvailable includes the cache already, clearing does not change it.
			mem = readMemInfo()
			if mem.get("MemFree", 0) * 100 >= mem.get("MemTotal", 0) * limit:
				return
		self.flush(self.showBanner)

	def flush(self, callback):
		"""callback(title, text) with the result. In the background: sync may have to wait for a disk."""
		self.callbacks.append(callback)
		if len(self.callbacks) > 1:
			return  # Still running, both get the result.
		self.before = readMemInfo()
		command = f"echo {cfg.type.value} > /proc/sys/vm/drop_caches"
		if cfg.sync.value:
			command = f"sync; {command}"
		if self.container.execute(command):
			self.flushed(-1)

	def flushed(self, retval):
		after = readMemInfo()
		print(f"[CacheFlush] type {cfg.type.value}, exit code {retval}, free {self.before.get('MemFree')} -> {after.get('MemFree')} kB")
		title = _("Clearing failed") if retval else _("Mem cleared")
		text = freeText(self.before, after)
		callbacks, self.callbacks = self.callbacks, []
		for callback in callbacks:
			callback(title, text)

	def showBanner(self, title, text):
		if cfg.scrinfo.value:
			self.showText(f"{title}   {text}")

	def showText(self, text):
		if self.banner is None:
			self.banner = self.session.instantiateDialog(CacheFlushBanner)
		self.banner["message"].setText(text)
		self.banner.show()
		self.bannerTimer.start(int(cfg.timescrinfo.value) * 1000, True)

	def hideBanner(self):  # Not kept: the skin can change without a restart of enigma2.
		self.bannerTimer.stop()
		if self.banner:
			self.session.deleteDialog(self.banner)
			self.banner = None


cacheFlush = CacheFlush()
