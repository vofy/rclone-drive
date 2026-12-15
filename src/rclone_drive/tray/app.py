"""The icon on the session bus: a StatusNotifierItem whose icon, number and menu follow the
mount's Status, polled every few seconds."""

import os
import subprocess

from gi.repository import Gio, GLib

from .interfaces import ITEM_XML, MENU_XML
from .status import Status, read_status

POLL_SECONDS = 2

# Standard icon names, so every icon theme has them.
ICONS = {
    "done": "weather-overcast-symbolic",  # a cloud: everything is uploaded
    "busy": "view-refresh-symbolic",  # uploading or downloading
    "error": "dialog-warning-symbolic",  # uploads failing, or the cache disk is full
    "down": "network-offline-symbolic",  # the mount isn't running
}


class Tray:
    def __init__(self, args):
        self.args = args
        self.name = args.name
        self.status = Status("down", "Starting")
        self.revision = 1
        self.menu = []  # (id, properties, action)
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)

        item = Gio.DBusNodeInfo.new_for_xml(ITEM_XML).interfaces[0]
        menu = Gio.DBusNodeInfo.new_for_xml(MENU_XML).interfaces[0]
        self.bus.register_object("/StatusNotifierItem", item, self.on_item_call, self.on_item_property, None)
        self.bus.register_object("/MenuBar", menu, self.on_menu_call, self.on_menu_property, None)

        self.bus_name = f"org.kde.StatusNotifierItem-{os.getpid()}-1"
        self.bus.call_sync(
            "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "RequestName",
            GLib.Variant("(su)", (self.bus_name, 0)), None, Gio.DBusCallFlags.NONE, -1, None,
        )
        # Register now and again whenever the panel restarts (GNOME Shell, the extension).
        self.watch = Gio.bus_watch_name_on_connection(
            self.bus, "org.kde.StatusNotifierWatcher", Gio.BusNameWatcherFlags.NONE, self.register, None
        )

        self.build_menu()
        self.poll()
        GLib.timeout_add_seconds(POLL_SECONDS, self.poll)

    # ------------------------------------------------------------ status
    def poll(self):
        status = read_status(self.args.socket)
        if status != self.status:
            changed_icon = status.state != self.status.state
            self.status = status
            self.build_menu()
            if changed_icon:
                self.emit("/StatusNotifierItem", "org.kde.StatusNotifierItem", "NewIcon")
            self.emit("/StatusNotifierItem", "org.kde.StatusNotifierItem", "NewToolTip")
            self.emit("/StatusNotifierItem", "org.kde.StatusNotifierItem", "XAyatanaNewLabel",
                      GLib.Variant("(ss)", (status.count, "")))
        return True

    # ------------------------------------------------------------ menu
    def build_menu(self):
        s, items = self.status, []

        def add(label=None, action=None, separator=False):
            if separator:
                props = {"type": GLib.Variant("s", "separator")}
            else:
                props = {
                    "label": GLib.Variant("s", label.replace("_", "__")),  # _ marks a mnemonic
                    "enabled": GLib.Variant("b", action is not None),
                }
            items.append((len(items) + 1, props, action))

        add(f"{self.name}: {s.summary}")
        for label, path in s.files:
            add(label, (lambda p=path: self.show_file(p)) if self.args.dir else None)
        if s.more:
            add(f"and {s.more} more")
        add(separator=True)
        if self.args.dir:
            add(f"Open {self.name}", lambda: self.open(self.args.dir))
        if self.args.log:
            add("Show log", lambda: self.open(self.args.log))
        if s.state == "down" and self.args.unit:
            add(f"Start {self.name}", self.start)

        self.menu = items
        self.revision += 1
        self.emit("/MenuBar", "com.canonical.dbusmenu", "LayoutUpdated", GLib.Variant("(ui)", (self.revision, 0)))

    def activate(self, item_id):
        for i, _props, action in self.menu:
            if i == item_id and action:
                GLib.idle_add(action)

    # ------------------------------------------------------------ actions
    def open(self, path):
        try:
            Gio.AppInfo.launch_default_for_uri(Gio.File.new_for_path(path).get_uri(), None)
        except GLib.Error:
            pass

    def show_file(self, path):
        """Selects the file in the file manager, or opens its folder."""
        full = os.path.join(self.args.dir, path)

        def done(bus, result):
            try:
                bus.call_finish(result)
            except GLib.Error:
                self.open(os.path.dirname(full))

        self.bus.call(
            "org.freedesktop.FileManager1", "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1",
            "ShowItems", GLib.Variant("(ass)", ([Gio.File.new_for_path(full).get_uri()], "")),
            None, Gio.DBusCallFlags.NONE, -1, None, done,
        )

    def start(self):
        subprocess.Popen(["systemctl", "--user", "start", self.args.unit])

    # ------------------------------------------------------------ D-Bus
    def emit(self, path, interface, signal_name, params=None):
        self.bus.emit_signal(None, path, interface, signal_name, params)

    def register(self, bus, _name, _owner):
        bus.call(
            "org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher", "org.kde.StatusNotifierWatcher",
            "RegisterStatusNotifierItem", GLib.Variant("(s)", (self.bus_name,)),
            None, Gio.DBusCallFlags.NONE, -1, None, None,
        )

    def on_item_call(self, _bus, _sender, _path, _interface, _method, _params, invocation):
        invocation.return_value(None)  # the menu does everything

    def on_item_property(self, _bus, _sender, _path, _interface, name):
        icon = ICONS[self.status.state]
        return {
            "Category": GLib.Variant("s", "ApplicationStatus"),
            "Id": GLib.Variant("s", "rclone-" + self.name.lower().replace(" ", "-")),
            "Title": GLib.Variant("s", self.name),
            "Status": GLib.Variant("s", "Active"),
            "IconName": GLib.Variant("s", icon),
            "AttentionIconName": GLib.Variant("s", icon),
            "OverlayIconName": GLib.Variant("s", ""),
            "IconThemePath": GLib.Variant("s", ""),
            "ToolTip": GLib.Variant("(sa(iiay)ss)", (icon, [], self.name, self.status.summary)),
            "ItemIsMenu": GLib.Variant("b", True),
            "Menu": GLib.Variant("o", "/MenuBar"),
            "XAyatanaLabel": GLib.Variant("s", self.status.count),
            "XAyatanaLabelGuide": GLib.Variant("s", ""),
        }[name]

    def on_menu_property(self, _bus, _sender, _path, _interface, name):
        return {
            "Version": GLib.Variant("u", 3),
            "TextDirection": GLib.Variant("s", "ltr"),
            "Status": GLib.Variant("s", "normal"),
            "IconThemePath": GLib.Variant("as", []),
        }[name]

    def on_menu_call(self, _bus, _sender, _path, _interface, method, params, invocation):
        if method == "GetLayout":
            children = [GLib.Variant("(ia{sv}av)", (i, props, [])) for i, props, _ in self.menu]
            root = (0, {"children-display": GLib.Variant("s", "submenu")}, children)
            invocation.return_value(GLib.Variant("(u(ia{sv}av))", (self.revision, root)))
        elif method == "GetGroupProperties":
            ids = params.unpack()[0]
            rows = [(i, props) for i, props, _ in self.menu if not ids or i in ids]
            invocation.return_value(GLib.Variant("(a(ia{sv}))", (rows,)))
        elif method == "GetProperty":
            item_id, name = params.unpack()
            props = next((p for i, p, _ in self.menu if i == item_id), {})
            if name in props:
                invocation.return_value(GLib.Variant("(v)", (props[name],)))
            else:
                invocation.return_dbus_error("com.canonical.dbusmenu.Error", f"No property {name}")
        elif method in ("Event", "EventGroup"):
            events = params.unpack()[0] if method == "EventGroup" else [params.unpack()]
            for item_id, event, _data, _time in events:
                if event == "clicked":
                    self.activate(item_id)
            invocation.return_value(None if method == "Event" else GLib.Variant("(ai)", ([],)))
        elif method == "AboutToShow":
            invocation.return_value(GLib.Variant("(b)", (False,)))
        elif method == "AboutToShowGroup":
            invocation.return_value(GLib.Variant("(aiai)", ([], [])))
