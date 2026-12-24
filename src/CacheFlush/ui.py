# The screens, loaded when the plugin is opened.
from enigma import gRGB

from Components.ActionMap import HelpableActionMap
from Components.Label import Label
from Components.ProgressBar import ProgressBar
from Components.Sources.StaticText import StaticText
from Screens.HelpMenu import HelpableScreen
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Screens.Setup import Setup

from . import PluginLanguageDomain, _, __version__
from .flush import MIN_FREE, availableSize, cacheFlush, cacheSize, cfg, kernelMinFree, readMemInfo, readNumber, readProcesses


class CacheFlushSetup(Setup):
	def __init__(self, session):
		# The language domain without a keyword: updatepot.sh searches the sources for its assignment.
		Setup.__init__(self, session, "CacheFlush", "Extensions/CacheFlush", PluginLanguageDomain)
		self["key_yellow"] = StaticText(_("Info"))
		self["key_blue"] = StaticText(_("Clear Now"))
		self["key_info"] = StaticText(_("INFO"))  # Shown by skins that have a place for it.
		self["cacheFlushActions"] = HelpableActionMap(self, ["ColorActions", "InfoActions"], {
			"info": (self.openAbout, _("About CacheFlush")),
			"yellow": (self.openInfo, _("Show the memory of the box")),
			"blue": (self.flush, _("Clear the cache now"))
		}, prio=-1)

	def keySave(self):
		session = self.session  # The screen may be gone after saving.
		Setup.keySave(self)
		cacheFlush.start(session)

	def openAbout(self):
		self.session.open(CacheFlushAbout)

	def openInfo(self):
		self.session.open(CacheFlushInfo)

	def flush(self):
		cacheFlush.flush(self.flushed)

	def flushed(self, title, text):
		if getattr(self, "execing", False):  # Not closed in the meantime.
			self.session.open(MessageBox, f"{title}\n\n{text}", MessageBox.TYPE_INFO, timeout=10)


class CacheFlushInfo(Screen, HelpableScreen):
	ROWS = 15  # Rows of one column, there are two of them.

	skin = """
	<screen name="CacheFlushInfo" position="center,center" size="900,600" resolution="1280,720" title="CacheFlush Info">
		<widget name="names" position="20,10" size="330,150" font="Regular;22" />
		<widget name="values" position="350,10" size="180,150" font="Regular;22" halign="right" />
		<widget name="hint" position="560,10" size="320,115" font="Regular;18" />
		<widget source="key_info" render="Label" position="560,130" size="320,30" font="Regular;18" valign="center" />
		<widget name="usage" position="20,170" size="860,16" borderWidth="1" borderColor="#808080" />
		<widget name="names1" position="20,200" size="240,345" font="Regular;18" />
		<widget name="values1" position="260,200" size="180,345" font="Regular;18" halign="right" />
		<widget name="names2" position="460,200" size="240,345" font="Regular;18" />
		<widget name="values2" position="700,200" size="180,345" font="Regular;18" halign="right" />
		<eLabel position="20,588" size="180,4" backgroundColor="#c00000" />
		<eLabel position="210,588" size="180,4" backgroundColor="#00a000" />
		<eLabel position="400,588" size="180,4" backgroundColor="#c0a000" />
		<eLabel position="590,588" size="180,4" backgroundColor="#0050d0" />
		<widget source="key_red" render="Label" position="20,553" size="180,32" font="Regular;20" halign="center" valign="center" />
		<widget source="key_green" render="Label" position="210,553" size="180,32" font="Regular;20" halign="center" valign="center" />
		<widget source="key_yellow" render="Label" position="400,553" size="180,32" font="Regular;20" halign="center" valign="center" />
		<widget name="page" position="780,553" size="100,32" font="Regular;20" halign="right" valign="center" />
		<widget source="key_blue" render="Label" position="590,553" size="180,32" font="Regular;20" halign="center" valign="center" />
	</screen>"""

	def __init__(self, session):
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.page = 0
		self.view = 0
		self.views = [  # Name on the yellow button, rows
			(_("Kernel"), self.kernelRows),
			(_("Programs"), self.programRows),
			(_("History"), self.historyRows)
		]
		self.setTitle(f"{_('CacheFlush Info')}  {__version__}")
		for name in ("names", "values", "names1", "values1", "names2", "values2", "page"):
			self[name] = Label()
		self["hint"] = Label()
		self["usage"] = ProgressBar()
		self["key_info"] = StaticText(f"{_('INFO')}: {_('About CacheFlush')}")
		self["key_red"] = StaticText(_("Cancel"))
		self["key_green"] = StaticText(_("Refresh"))
		self["key_yellow"] = StaticText()
		self["key_blue"] = StaticText(_("Clear Now"))
		self["actions"] = HelpableActionMap(self, ["OkCancelActions", "ColorActions", "DirectionActions", "InfoActions"], {
			"info": (self.openAbout, _("About CacheFlush")),
			"cancel": (self.close, _("Cancel")),
			"red": (self.close, _("Cancel")),
			"ok": (self.refresh, _("Refresh")),
			"green": (self.refresh, _("Refresh")),
			"yellow": (self.nextView, _("Kernel, programs or history")),
			"blue": (self.flush, _("Clear the cache now")),
			"up": (self.previousPage, _("Previous page")),
			"left": (self.previousPage, _("Previous page")),
			"down": (self.nextPage, _("Next page")),
			"right": (self.nextPage, _("Next page"))
		}, prio=-1)
		self.onLayoutFinish.append(self.refresh)

	def openAbout(self):
		self.session.open(CacheFlushAbout)

	def nextView(self):
		self.view = (self.view + 1) % len(self.views)
		self.page = 0
		self.refresh()

	def previousPage(self):
		self.page -= 1
		self.refresh()

	def nextPage(self):
		self.page += 1
		self.refresh()

	def flush(self):
		cacheFlush.flush(self.flushed)

	def flushed(self, title, text):
		if getattr(self, "instance", None):  # Not closed in the meantime.
			self.refresh()
			self["hint"].setText(f"{title}\n{text}")

	def refresh(self):
		mem = readMemInfo()
		total = mem.get("MemTotal", 0)
		if not total:
			return
		available = availableSize(mem)
		used = 100 * (total - available) // total
		summary = [(_("Memory:"), total), (_("Used:"), total - available), (_("Cache:"), cacheSize(mem)), (_("Available:"), available), (_("Free:"), mem.get("MemFree", 0))]
		self["names"].setText("\n".join([name for name, _size in summary]))
		self["values"].setText("\n".join([f"{size // 1024} {_('MB')}" for _name, size in summary]))
		color = 0x20B040
		if used >= 90:
			color = 0xE02020
		elif used >= 75:
			color = 0xE0C000
		self["usage"].instance.setForegroundColor(gRGB(color))
		self["usage"].setValue(used)

		hint, rows = self.views[self.view][1](mem)
		self["hint"].setText(hint)
		self["key_yellow"].setText(self.views[(self.view + 1) % len(self.views)][0])
		pages = max(0, len(rows) - 1) // (2 * self.ROWS) + 1
		self.page %= pages
		first = self.page * 2 * self.ROWS
		for column in (1, 2):
			part = rows[first:first + self.ROWS]
			first += self.ROWS
			self[f"names{column}"].setText("\n".join([row[0] for row in part]))
			self[f"values{column}"].setText("\n".join([row[1] for row in part]))
		self["page"].setText(f"{self.page + 1} / {pages}")

	def kernelRows(self, mem):
		rows = [("min_free_kbytes", f"{readNumber(MIN_FREE)} kB"), (f"min_free_kbytes ({_('Default')})", f"{kernelMinFree()} kB")]
		rows += [(name, str(size) if name.startswith("HugePages_") else f"{size} kB") for name, size in mem.items()]
		return _("The cache is no lost memory: the kernel frees it when a program needs memory."), rows

	def programRows(self, mem):
		rows = [(name, f"{size / 1024:.1f} {_('MB')}") for size, name in readProcesses()]
		return _("Memory of the running programs. Shared libraries are counted in each of them."), rows

	def historyRows(self, mem):
		rows = [(_("Time"), f"{_('Available')} / Enigma2")]
		rows += [(time, f"{available // 1024} / {own // 1024} {_('MB')}") for time, available, own in reversed(cacheFlush.history)]
		if not cfg.history.value:
			return _("The history is switched off in the settings."), []
		if cacheFlush.isFalling():
			return _("The available memory keeps falling. Maybe a plugin does not free its memory."), rows
		return _("One value every 10 minutes, for one day. It starts again after a restart of enigma2."), rows


class CacheFlushAbout(Screen, HelpableScreen):
	skin = """
	<screen name="CacheFlushAbout" position="center,center" size="900,440" resolution="1280,720" title="About CacheFlush">
		<widget name="names" position="20,10" size="220,370" font="Regular;22" />
		<widget name="values" position="250,10" size="630,370" font="Regular;22" />
		<eLabel position="20,428" size="180,4" backgroundColor="#c00000" />
		<widget source="key_red" render="Label" position="20,393" size="180,32" font="Regular;20" halign="center" valign="center" />
	</screen>"""

	def __init__(self, session):
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.setTitle(_("About CacheFlush"))
		lines = [
			(_("Version"), __version__),
			(_("License"), "GNU GPL 2+"),
			("", ""),
			(_("Authors"), "shamann, ims (2012, ClearMem)"),
			(_("Idea"), "moulikpeta"),
			(_("Contributors"), "Dima73, persianpros, Captain, jbleyel,"),
			("", "popking159, Masta2002"),
			("", ""),
			(_("Translators"), "ims (cs), Masta2002 (de), Orlandox (fi),"),
			("", "Vytenis P. (lt), Dima73 (ru), shamann (sk),"),
			("", "vovan43 (uk), jack2015 (zh_CN)"),
			("", ""),
			(_("Source code"), "github.com/oe-alliance-plugins/CacheFlush")
		]
		self["names"] = Label("\n".join([line[0] for line in lines]))
		self["values"] = Label("\n".join([line[1] for line in lines]))
		self["key_red"] = StaticText(_("Close"))
		self["actions"] = HelpableActionMap(self, ["OkCancelActions", "ColorActions"], {
			"ok": (self.close, _("Close")),
			"cancel": (self.close, _("Close")),
			"red": (self.close, _("Close"))
		}, prio=-1)
