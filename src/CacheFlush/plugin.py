# CacheFlush, coded by shamann & ims (c)2012 as ClearMem on a basic idea by moulikpeta
#
# This program is free software; you can redistribute it and/or modify it under the terms of the
# GNU General Public License as published by the Free Software Foundation; either version 2 of the
# License, or (at your option) any later version.
#
# Loaded at the start of enigma2: only the settings needed there. flush.py is loaded when the
# plugin has something to do, ui.py when it is opened.
from Components.config import ConfigSelection, ConfigSubsection, ConfigYesNo, config
from Components.SystemInfo import BoxInfo
from Plugins.Plugin import PluginDescriptor

from . import _

config.plugins.CacheFlush = ConfigSubsection()
config.plugins.CacheFlush.enable = ConfigYesNo(default=False)
config.plugins.CacheFlush.history = ConfigYesNo(default=False)
config.plugins.CacheFlush.warn = ConfigSelection(default="0", choices=[("0", _("off"))] + [(str(x), _("below %d%%") % x) for x in (5, 10, 15, 20)])
config.plugins.CacheFlush.where = ConfigSelection(default="0", choices=[
	("0", _("plugins")),
	("1", _("menu-system")),
	("2", _("extensions")),
	("3", _("event info"))
])


def sessionStart(reason, session=None, **kwargs):
	settings = config.plugins.CacheFlush
	if reason == 0 and session is not None and (settings.enable.value or settings.history.value or settings.warn.value != "0"):
		from .flush import cacheFlush
		cacheFlush.start(session)


def main(session, *args, **kwargs):
	from .ui import CacheFlushSetup
	session.open(CacheFlushSetup)


def systemMenu(menuid, **kwargs):
	# openATV: "extended" is the menu "System", "system" is "Usage & GUI".
	menu = "extended" if BoxInfo.getItem("distro") == "openatv" else "system"
	return [(_("Setup CacheFlush"), main, "CacheFlush", None)] if menuid == menu else []


def Plugins(**kwargs):
	entry = {"name": "CacheFlush", "description": _("Automatic cache flushing"), "needsRestart": True, "fnc": main}
	where = config.plugins.CacheFlush.where.value
	if where == "1":
		entry.update(where=PluginDescriptor.WHERE_MENU, fnc=systemMenu)
	elif where == "2":
		entry.update(where=PluginDescriptor.WHERE_EXTENSIONSMENU)
	elif where == "3":
		entry.update(where=PluginDescriptor.WHERE_EVENTINFO)
	else:
		entry.update(where=PluginDescriptor.WHERE_PLUGINMENU, icon="plugin.png")  # Drawn for WQHD, the plugin browser scales it.
	return [
		PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, fnc=sessionStart),
		PluginDescriptor(**entry)
	]
