"""GTK 4 interface, designed first for Orca and the keyboard.

Accessibility choices (checked on the AT-SPI tree of GTK 4.24):
- focus is on the row itself, not on the triangle (which would be announced
  as "button"); the row carries a computed label (name, type, preview,
  collapsed/expanded) and a description (level, position among siblings),
  because the level and position GTK exposes for a flattened list are wrong;
- standard tree arrows; typing jumps among siblings;
- nothing is announced when focus moves (Orca reads the row); only what
  arrives later is announced: expansion done, command result, errors, end of
  search.
"""

from __future__ import annotations

import time
from typing import Callable, Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, GObject, Gtk  # noqa: E402

from . import describe as D  # noqa: E402
from .favorites import Favorites  # noqa: E402
from .history import History  # noqa: E402
from .i18n import N_, _, ngettext  # noqa: E402
from .paths import (Path, PathSyntaxError, format_path, is_identifier,  # noqa: E402
                    parse_path, seg_label, seg_spoken)
from .repl import ReplCancelled, ReplCrashed, ReplTimeout  # noqa: E402
from .windowstate import WindowState  # noqa: E402
from .worker import HIGH, LOW, NORMAL, Worker  # noqa: E402

INFO_BATCH = 100
APP_ID = "io.github.pcressant.NixReplBrowser"


# ---------------------------------------------------------------- data


class Node:
    """A tree node. Changed only in the GTK thread."""

    def __init__(self, key, parent: Optional["Node"], level: int) -> None:
        self.key = key
        self.parent = parent
        self.level = level
        self.path: Path = () if parent is None else parent.path + (key,)
        self.info: Optional[dict] = None
        self.info_pending = False
        self.keys: Optional[list] = None     # children keys; None = not loaded
        self._kids: dict[int, Node] = {}
        self._index: Optional[dict] = None
        self.loading = False
        self.error: Optional[str] = None
        self.waiters: list[Callable[[bool], None]] = []
        self.model: Optional[ChildModel] = None
        self._item: Optional[RowItem] = None

    @property
    def item(self) -> "RowItem":
        if self._item is None:
            self._item = RowItem(self)
        return self._item

    def child(self, i: int) -> "Node":
        n = self._kids.get(i)
        if n is None:
            n = self._kids[i] = Node(self.keys[i], self, self.level + 1)
        return n

    def index_of(self, key) -> Optional[int]:
        if self.keys is None:
            return None
        if isinstance(self.keys, range):
            return key if isinstance(key, int) and key in self.keys else None
        if self._index is None:
            self._index = {k: i for i, k in enumerate(self.keys)}
        return self._index.get(key)

    def set_keys(self, keys) -> None:
        self.keys = keys
        self._kids = {}
        self._index = None

    @property
    def position(self) -> tuple[int, int]:
        """(1-based rank, number of siblings)"""
        p = self.parent
        if p is None or p.keys is None:
            return (1, 1)
        return ((p.index_of(self.key) or 0) + 1, len(p.keys))


class RowItem(GObject.Object):
    __gsignals__ = {"changed": (GObject.SignalFlags.RUN_FIRST, None, ())}

    def __init__(self, node: Node) -> None:
        super().__init__()
        self.node = node


class ChildModel(GObject.Object, Gio.ListModel):
    """Children of a node. The first `get_n_items` (expansion) starts loading."""

    def __init__(self, node: Node, on_first_use: Callable[[Node], None]) -> None:
        super().__init__()
        self.node = node
        self._on_first_use = on_first_use

    def do_get_item_type(self):
        return RowItem.__gtype__

    def do_get_n_items(self) -> int:
        if self.node.keys is None:
            self._on_first_use(self.node)
            return 0
        return len(self.node.keys)

    def do_get_item(self, position: int):
        keys = self.node.keys
        if keys is None or not 0 <= position < len(keys):
            return None
        return self.node.child(position).item


# ---------------------------------------------------------------- window


def _labelled(text: str, widget: Gtk.Widget, heading: bool = False) -> Gtk.Label:
    """Visible label + mnemonic + "labelled by" relation for Orca.
    `heading`: title of a zone, shown in bold."""
    lbl = Gtk.Label(label=text, use_underline=True, xalign=0)
    lbl.set_mnemonic_widget(widget)
    if heading:
        lbl.add_css_class("heading")
    return lbl


def _text_view(**props) -> Gtk.TextView:
    """Read-only text zone, with some room around the text."""
    view = Gtk.TextView(editable=False, cursor_visible=True, **props)
    for side in ("top", "bottom", "left", "right"):
        getattr(view, f"set_{side}_margin")(8)
    return view


def _text_row(text: str) -> Gtk.ListBoxRow:
    """List row whose accessible name is its text (otherwise Orca reads an empty name)."""
    row = Gtk.ListBoxRow()
    row.set_child(Gtk.Label(label=text, xalign=0))
    row.update_property([Gtk.AccessibleProperty.LABEL], [text])
    return row


def _on_enter(widget: Gtk.Widget, callback) -> None:
    """Enter triggers `callback` (GtkSpinButton does not emit "activate" on Enter)."""
    def pressed(_c, keyval, _code, _state):
        if Gdk.keyval_name(keyval) in ("Return", "KP_Enter"):
            if isinstance(widget, Gtk.SpinButton):
                widget.update()
            callback()
            return True
        return False

    kc = Gtk.EventControllerKey()
    kc.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
    kc.connect("key-pressed", pressed)
    widget.add_controller(kc)


def _scrolled(child: Gtk.Widget) -> Gtk.ScrolledWindow:
    sw = Gtk.ScrolledWindow(child=child)
    sw.set_vexpand(True)
    sw.set_hexpand(True)
    return sw


class _FocusEntryBox(Gtk.Box):
    """Box whose focus entry (Tab, Shift+Tab) is handed to `on_enter`.

    Without it, GTK enters a Gtk.ListView from its end: Shift+Tab from the
    details went to the last row of the tree instead of the row we left.
    `on_enter` returns True if it placed the focus itself."""

    def __init__(self, on_enter: Callable[[], bool], **kw) -> None:
        super().__init__(**kw)
        self._on_enter = on_enter

    def do_focus(self, direction: Gtk.DirectionType) -> bool:
        if self.get_focus_child() is None and self._on_enter():
            return True
        return Gtk.Box.do_focus(self, direction)


def _children_text(n: int) -> str:
    return _("empty") if n == 0 else ngettext("{n} child", "{n} children", n)


def _results_text(n: int) -> str:
    return ngettext("{n} result", "{n} results", n)


class BrowserWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application, worker: Worker, favorites: Favorites,
                 subtitle: str = "") -> None:
        super().__init__(application=app, title=_("Nix REPL Browser") + (f" — {subtitle}" if subtitle else ""))
        self.worker = worker
        self.session = worker.session
        self.favorites = favorites
        self.history = History()
        self.geometry = WindowState.load()
        self.set_default_size(self.geometry.width, self.geometry.height)
        if self.geometry.maximized:
            self.maximize()
        self.connect("close-request", self._save_geometry)

        self.root = Node(None, None, 0)
        self.root.model = ChildModel(self.root, self._load_children)
        self._info_wanted: dict[Node, set[int]] = {}
        self._info_flush_id = 0
        self._details_timer = 0
        self._details_node: Optional[Node] = None
        self._focus_node: Optional[Node] = None
        self._focus_level_changed = True
        self._reveal_token = 0
        self._revealing = False
        self._typeahead = ""
        self._typeahead_time = 0.0
        self._cmd_history: list[str] = []
        self._cmd_pos = 0
        self._busy_timer = 0
        self._busy_label: Optional[str] = None
        self._bound: dict[int, tuple] = {}

        self._build()
        self._install_actions()
        self._start_repl()

    # ------------------------------------------------------------ construction

    def _build(self) -> None:
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for side in ("top", "bottom", "start", "end"):
            getattr(outer, f"set_margin_{side}")(6)

        # top bar
        bar = Gtk.Box(spacing=6)
        self.back_btn = Gtk.Button(label=_("← Back"), tooltip_text=_("Alt+Left"))
        self.back_btn.connect("clicked", lambda *_args: self.go_back())
        self.fwd_btn = Gtk.Button(label=_("Forward →"), tooltip_text=_("Alt+Right"))
        self.fwd_btn.connect("clicked", lambda *_args: self.go_forward())
        self.path_entry = Gtk.Entry(hexpand=True, placeholder_text=_("e.g. pkgs.python3Packages.requests"))
        self.path_entry.connect("activate", self._on_path_activate)
        search_btn = Gtk.Button(label=_("Search…"), tooltip_text="Ctrl+F")
        search_btn.connect("clicked", lambda *_args: self.open_search())
        fav_btn = Gtk.Button(label=_("Favorites…"), tooltip_text="Ctrl+B")
        fav_btn.connect("clicked", lambda *_args: self.open_favorites())
        help_btn = Gtk.Button(label=_("Help"), tooltip_text="F1")
        help_btn.connect("clicked", lambda *_args: self.open_help())
        bar.append(self.back_btn)
        bar.append(self.fwd_btn)
        bar.append(_labelled(_("_Go to:"), self.path_entry))
        bar.append(self.path_entry)
        bar.append(search_btn)
        bar.append(fav_btn)
        bar.append(help_btn)
        outer.append(bar)

        # tree
        self.tree_model = Gtk.TreeListModel.new(self.root.model, False, False, self._create_child_model)
        self.selection = Gtk.SingleSelection(model=self.tree_model)
        self.selection.connect("notify::selected-item", self._on_selected)
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._row_setup)
        factory.connect("bind", self._row_bind)
        factory.connect("unbind", self._row_unbind)
        self.listview = Gtk.ListView(model=self.selection, factory=factory)
        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._on_tree_key)
        self.listview.add_controller(keys)
        self.listview.connect("activate", self._on_tree_activate)
        tree_box = _FocusEntryBox(self._focus_selected_row, orientation=Gtk.Orientation.VERTICAL, spacing=4)
        tree_box.append(_labelled(_("Scope _tree"), self.listview, heading=True))
        tree_box.append(_scrolled(self.listview))

        # details
        self.details_view = _text_view(wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self.depth_spin = Gtk.SpinButton.new_with_range(1, 8, 1)
        self.depth_spin.set_value(2)
        show_btn = Gtk.Button(label=_("Show value"), tooltip_text="Ctrl+P")
        show_btn.connect("clicked", lambda *_args: self.show_value())
        copy_btn = Gtk.Button(label=_("Copy path"), tooltip_text=_("Ctrl+Shift+C"))
        copy_btn.connect("clicked", lambda *_args: self.copy_path())
        insert_btn = Gtk.Button(label=_("Insert into command"), tooltip_text="Ctrl+I")
        insert_btn.connect("clicked", lambda *_args: self.insert_path())
        favadd_btn = Gtk.Button(label=_("Add to favorites…"), tooltip_text="Ctrl+D")
        favadd_btn.connect("clicked", lambda *_args: self.add_favorite())
        depth_box = Gtk.Box(spacing=6)
        depth_box.append(_labelled(_("De_pth:"), self.depth_spin))
        depth_box.append(self.depth_spin)
        depth_box.append(show_btn)
        more_box = Gtk.Box(spacing=6)
        for w in (copy_btn, insert_btn, favadd_btn):
            more_box.append(w)
        details_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        details_box.append(_labelled(_("_Details"), self.details_view, heading=True))
        details_box.append(_scrolled(self.details_view))
        details_box.append(depth_box)
        details_box.append(more_box)

        self.top_paned = top = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL,
                                         position=self.geometry.tree_width)
        top.set_start_child(tree_box)
        top.set_end_child(details_box)
        top.set_shrink_start_child(False)
        top.set_shrink_end_child(False)

        # console
        self.output_view = _text_view(monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self.cmd_entry = Gtk.Entry(hexpand=True, placeholder_text=_("nix repl command, e.g. pkgs = import <nixpkgs> {}"))
        self.cmd_entry.connect("activate", self._on_cmd_activate)
        ck = Gtk.EventControllerKey()
        ck.connect("key-pressed", self._on_cmd_key)
        self.cmd_entry.add_controller(ck)
        console = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        console.append(_labelled(_("REPL _output"), self.output_view, heading=True))
        console.append(_scrolled(self.output_view))
        cmd_line = Gtk.Box(spacing=6)
        cmd_line.append(_labelled(_("_Command:"), self.cmd_entry))
        cmd_line.append(self.cmd_entry)
        console.append(cmd_line)

        self.main_paned = main = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL,
                                           position=self.geometry.top_height)
        main.set_start_child(top)
        main.set_end_child(console)
        main.set_vexpand(True)
        outer.append(main)

        self.status = Gtk.Label(xalign=0, ellipsize=3)
        outer.append(self.status)
        self.set_child(outer)
        self._update_history_buttons()

    def _install_actions(self) -> None:
        app = self.get_application()
        table = [
            ("goto", self.focus_path_entry, ["<Control>l"]),
            ("search", self.open_search, ["<Control>f"]),
            ("favorites", self.open_favorites, ["<Control>b"]),
            ("add-favorite", self.add_favorite, ["<Control>d"]),
            ("back", self.go_back, ["<Alt>Left"]),
            ("forward", self.go_forward, ["<Alt>Right"]),
            ("show", self.show_value, ["<Control>p"]),
            ("copy-path", self.copy_path, ["<Control><Shift>c"]),
            ("insert-path", self.insert_path, ["<Control>i"]),
            ("reload", self.reload_node, ["F5"]),
            ("cancel", self.cancel, ["Escape"]),
            ("help", self.open_help, ["F1"]),
            ("next-zone", lambda: self.cycle_zone(1), ["F6"]),
            ("prev-zone", lambda: self.cycle_zone(-1), ["<Shift>F6"]),
            ("zone-tree", lambda: self.focus_zone(0), ["<Control>1"]),
            ("zone-details", lambda: self.focus_zone(1), ["<Control>2"]),
            ("zone-command", lambda: self.focus_zone(2), ["<Control>3"]),
            ("zone-output", lambda: self.focus_zone(3), ["<Control>4"]),
            ("quit", self.close, ["<Control>q"]),
        ]
        for name, fn, accels in table:
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", lambda _a, _p, f=fn: f())
            self.add_action(act)
            app.set_accels_for_action(f"win.{name}", accels)

    def _save_geometry(self, *_args) -> bool:
        g = self.geometry
        g.maximized = self.is_maximized()
        if not g.maximized:  # keep the normal size to come back to
            g.width, g.height = self.get_default_size()
        g.tree_width = self.top_paned.get_position()
        g.top_height = self.main_paned.get_position()
        g.save()
        return False  # let the window close

    # ------------------------------------------------------------ announcements / state

    def announce(self, msg: str, assertive: bool = False) -> None:
        prio = (Gtk.AccessibleAnnouncementPriority.HIGH if assertive
                else Gtk.AccessibleAnnouncementPriority.MEDIUM)
        self.announce_msg = msg  # for the tests
        # What Orca hears is also shown, for those who look at the screen.
        self.set_status(msg[:1].upper() + msg[1:])
        try:
            super().announce(msg, prio)
        except (AttributeError, TypeError):
            pass

    def set_status(self, msg: str) -> None:
        self.status.set_text(msg)

    def on_busy(self, label: Optional[str]) -> None:
        if self._busy_timer:
            GLib.source_remove(self._busy_timer)
            self._busy_timer = 0
        self._busy_label = label
        if label is None:
            return

        def still_busy():
            self._busy_timer = 0
            if self._busy_label == label:
                what = label[0].upper() + label[1:]
                self.set_status(_("{task} in progress… (Escape to cancel)").format(task=what))
                self.announce(_("{task} in progress, Escape to cancel").format(task=label))
            return GLib.SOURCE_REMOVE

        self._busy_timer = GLib.timeout_add(1500, still_busy)

    def _error_text(self, exc: BaseException) -> str:
        if isinstance(exc, ReplCancelled):
            return _("cancelled")
        if isinstance(exc, (ReplTimeout, ReplCrashed)):
            return _("{error} (REPL session restarted)").format(error=exc)
        return str(exc)

    # ------------------------------------------------------------ start

    def _start_repl(self) -> None:
        self.set_status(_("Starting the REPL…"))

        def done(out, err):
            if err is not None:
                msg = self._error_text(err)
                details = getattr(err, "details", "")
                failed = _("The REPL did not start: {error}").format(error=msg)
                self.append_output(f"# {failed}\n{details}".rstrip())
                self.set_status(failed)
                self.announce(failed, assertive=True)
                self.cmd_entry.grab_focus()
                return
            banner = "\n".join(l for l in out.stderr.splitlines()
                               if l.strip() and not l.startswith(("Nix ", "Type :?")))
            if banner:
                self.append_output(banner)
            self._set_scope(self.session.scope, reset=True)
            n = len(self.session.scope)
            if n:
                self.set_status(ngettext("REPL ready: {n} variable in scope.",
                                         "REPL ready: {n} variables in scope.", n))
                self.announce(ngettext("REPL ready, {n} variable in scope",
                                       "REPL ready, {n} variables in scope", n))
                self.listview.grab_focus()
            else:
                hint = _("Empty scope. Type a command, for example: "
                         "pkgs = import <nixpkgs> {}   or   :lf .")
                self.append_output("# " + hint)
                self.set_status(hint)
                self.announce(_("REPL ready. {hint}").format(hint=hint))
                self.cmd_entry.grab_focus()

        self.worker.submit(lambda s: s.start(), done, HIGH, label=_("starting the REPL"))

    # ------------------------------------------------------------ scope

    def _set_scope(self, names: list[str], reset: bool = False, changed: tuple = ()) -> None:
        """Updates the first level. `changed`: redefined names (subtree to drop)."""
        root = self.root
        old = root.keys or []
        if reset or root.keys is None:
            root.set_keys(list(names))
            root.loading = False
            self.root.model.items_changed(0, len(old), len(names))
            return
        # insertions and replacements one by one, so as not to lose the position
        for name in names:
            if name in old and name not in changed:
                continue
            new_keys = sorted(set(root.keys) | {name}, key=str.lower)
            i = new_keys.index(name)
            replaced = name in root.keys
            kids = root._kids
            # shift the nodes already created
            shifted = {}
            for j, n in kids.items():
                if replaced and j == i:
                    continue
                shifted[j + (0 if replaced or j < i else 1)] = n
            root.keys = new_keys
            root._kids = shifted
            root._index = None
            self.root.model.items_changed(i, 1 if replaced else 0, 1)
        self._refresh_all_rows()  # "i of n" changed for the rows already shown

    def _refresh_all_rows(self) -> None:
        for li, *_rest in list(self._bound.values()):
            self._refresh_row(li)

    # ------------------------------------------------------------ loading

    def _create_child_model(self, item: RowItem):
        node = item.node
        if D.expandable(node.info) is False:
            return None
        if node.info and node.info.get("t") == "inaccessible":
            return None
        if node.model is None:
            node.model = ChildModel(node, self._load_children)
        return node.model

    def _load_children(self, node: Node) -> None:
        if node.loading or node.keys is not None or node is self.root:
            return
        node.loading = True
        announce = not self._revealing

        def done(res, err):
            node.loading = False
            if err is not None:
                node.error = self._error_text(err)
                node.set_keys([])
                if node.info is None or node.info.get("t") not in ("error", "timeout"):
                    node.info = {"t": "error", "msg": node.error}
                    node.item.emit("changed")
                self.announce(D.field(seg_spoken(node.key), node.error))
                ok = False
            else:
                t = res.get("t")
                if t == "set":
                    node.set_keys(res["names"])
                elif t == "list":
                    node.set_keys(range(res["n"]))
                else:
                    node.set_keys([])
                n = len(node.keys)
                if announce:
                    if t in ("set", "list"):
                        self.announce(_children_text(n))
                    else:
                        self.announce(_("no children"))
                ok = True
            if node.model is not None and node.keys:
                node.model.items_changed(0, 0, len(node.keys))
            self.set_status(D.field(format_path(node.path),
                                    node.error or ngettext("{n} child", "{n} children", len(node.keys))))
            waiters, node.waiters = node.waiters, []
            for w in waiters:
                w(ok)

        self.worker.submit(lambda s: s.listing(node.path), done, HIGH,
                           label=_("expanding {path}").format(path=format_path(node.path)))

    def _want_info(self, node: Node) -> None:
        if node.info is not None or node.info_pending or node.parent is None:
            return
        node.info_pending = True
        self._info_wanted.setdefault(node.parent, set()).add(node.parent.index_of(node.key))
        if not self._info_flush_id:
            self._info_flush_id = GLib.idle_add(self._flush_info)

    def _flush_info(self) -> bool:
        self._info_flush_id = 0
        wanted, self._info_wanted = self._info_wanted, {}
        for parent, idxs in wanted.items():
            order = sorted(i for i in idxs if i is not None)
            for start in range(0, len(order), INFO_BATCH):
                chunk = order[start:start + INFO_BATCH]
                keys = [parent.keys[i] for i in chunk]
                nodes = [parent.child(i) for i in chunk]

                def done(res, err, nodes=nodes):
                    for n, inf in zip(nodes, res or []):
                        n.info = inf
                    for n in nodes:
                        n.info_pending = False
                        if n.info is not None:
                            n.item.emit("changed")
                    if err is not None and not isinstance(err, ReplCancelled):
                        self.set_status(_("Previews unavailable: {error}").format(error=self._error_text(err)))

                self.worker.submit(lambda s, p=parent.path, k=keys: s.infos(p, k), done, LOW)
        return GLib.SOURCE_REMOVE

    # ------------------------------------------------------------ rows

    def _row_setup(self, _factory, li: Gtk.ListItem) -> None:
        # All visual content has the "presentation" role: invisible to Orca,
        # which reads only the row label (otherwise it reads the triangle,
        # "collapsed button", then each column). Checked with Orca 51.
        hide = Gtk.AccessibleRole.PRESENTATION
        box = Gtk.Box(spacing=12, accessible_role=hide)
        # The name column (indentation included) has a fixed minimum width, and
        # leaves keep the room of the triangle: the type and preview columns
        # line up whatever the depth. A longer name only pushes its own row.
        exp = Gtk.TreeExpander(accessible_role=hide, indent_for_icon=True)
        exp.set_size_request(260, -1)
        exp.set_can_focus(False)
        exp.set_focusable(False)
        name = Gtk.Label(xalign=0, accessible_role=hide)
        exp.set_child(name)
        tag = Gtk.Label(xalign=0, width_chars=10, accessible_role=hide)
        tag.add_css_class("dim-label")
        prev = Gtk.Label(xalign=0, ellipsize=3, hexpand=True, accessible_role=hide)
        prev.add_css_class("dim-label")
        box.append(exp)
        box.append(tag)
        box.append(prev)
        li.set_child(box)
        li.set_focusable(True)

    def _row_bind(self, _factory, li: Gtk.ListItem) -> None:
        row: Gtk.TreeListRow = li.get_item()
        item: RowItem = row.get_item()
        li.get_child().get_first_child().set_list_row(row)
        h1 = item.connect("changed", lambda *_args: self._refresh_row(li))
        h2 = row.connect("notify::expanded", lambda *_args: self._refresh_row(li))
        self._bound[id(li)] = (li, item, h1, row, h2)
        self._refresh_row(li)
        self._want_info(item.node)

    def _row_unbind(self, _factory, li: Gtk.ListItem) -> None:
        entry = self._bound.pop(id(li), None)
        if entry:
            _li, item, h1, row, h2 = entry
            item.disconnect(h1)
            row.disconnect(h2)

    def row_label(self, node: Node, expanded: bool, with_level: bool = True) -> tuple[str, str]:
        label = f"{seg_spoken(node.key)}, {D.type_phrase(node.info)}"
        if D.expandable(node.info):
            label += ", " + (_("expanded") if expanded else _("collapsed"))
        i, n = node.position
        desc = _("{index} of {count}").format(index=i, count=n)
        return label, (_("level {level}, {position}").format(level=node.level, position=desc)
                       if with_level else desc)

    def _refresh_row(self, li: Gtk.ListItem) -> None:
        row = li.get_item()
        if row is None:
            return
        node = row.get_item().node
        exp = li.get_child().get_first_child()
        tag = exp.get_next_sibling()
        prev = tag.get_next_sibling()
        exp.get_child().set_text(seg_label(node.key))
        tag.set_text(D.type_tag(node.info))
        prev.set_text(D.preview(node.info))
        exp.set_hide_expander(D.expandable(node.info) is False)
        label, desc = self.row_label(node, row.get_expanded(),
                                     with_level=node is not self._focus_node or self._focus_level_changed)
        li.set_accessible_label(label)  # Orca reads a focused label again by itself when it changes
        li.set_accessible_description(desc)

    # ------------------------------------------------------------ selection and details

    def selected_row(self) -> Optional[Gtk.TreeListRow]:
        return self.selection.get_selected_item()

    def selected_node(self) -> Optional[Node]:
        row = self.selected_row()
        return row.get_item().node if row is not None else None

    def _on_selected(self, *_args):
        node = self.selected_node()
        if node is None:
            return
        # As in a native tree: the level is spoken only when it changes.
        self._focus_level_changed = node.level != (self._focus_node.level if self._focus_node else None)
        self._focus_node = node
        for li, _item, _h1, row, _h2 in list(self._bound.values()):
            if row is self.selected_row():
                self._refresh_row(li)
                break
        self.set_status(format_path(node.path))
        if self._details_timer:
            GLib.source_remove(self._details_timer)
        self._details_timer = GLib.timeout_add(150, self._request_details, node)

    def _request_details(self, node: Node) -> bool:
        self._details_timer = 0
        self._details_node = node
        if node.info and node.info.get("t") == "inaccessible":
            self.set_details(D.field(_("Path"), node.key) + "\n"
                             + _("This name cannot be used as a Nix variable."))
            return GLib.SOURCE_REMOVE

        def done(d, err):
            if node is not self._details_node:
                return
            if err is not None:
                self.set_details(D.field(_("Path"), format_path(node.path)) + "\n"
                                 + D.field(_("Error"), self._error_text(err)))
                return
            self.set_details(D.details_text(node.path, d))
            short = {k: d[k] for k in ("t", "n", "name", "functor", "args", "len", "msg") if k in d}
            if "v" in d:
                v = d["v"]
                short["v"] = v[:200] if isinstance(v, str) else v
            if node.info != short:
                node.info = short
                node.item.emit("changed")

        self.worker.submit(lambda s: s.details(node.path), done, NORMAL, key="details",
                           label=_("details of {path}").format(path=format_path(node.path)))
        return GLib.SOURCE_REMOVE

    def set_details(self, text: str) -> None:
        buf = self.details_view.get_buffer()
        buf.set_text(text)
        buf.place_cursor(buf.get_start_iter())

    # ------------------------------------------------------------ keyboard in the tree

    def focus_row(self, row: Optional[Gtk.TreeListRow]) -> None:
        if row is None:
            return
        pos = row.get_position()
        self.listview.grab_focus()
        self.listview.scroll_to(pos, Gtk.ListScrollFlags.FOCUS | Gtk.ListScrollFlags.SELECT, None)

        # After a jump, rows above are still being laid out when GTK scrolls,
        # and the target can end up just below the visible part: scroll again.
        def again():
            if self.selection.get_selected() == pos:
                self.listview.scroll_to(pos, Gtk.ListScrollFlags.NONE, None)
            return GLib.SOURCE_REMOVE

        GLib.timeout_add(150, again)

    def _focus_selected_row(self) -> bool:
        row = self.selected_row()
        if row is None:
            return False
        self.focus_row(row)
        return True

    def _sibling_row(self, row: Gtk.TreeListRow, index: int) -> Optional[Gtk.TreeListRow]:
        parent = row.get_parent()
        if parent is None:
            return self.tree_model.get_child_row(index)
        return parent.get_child_row(index)

    def _on_tree_key(self, _ctrl, keyval, _code, state) -> bool:
        mods = state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK
                        | Gdk.ModifierType.SUPER_MASK)
        if mods:
            return False
        row = self.selected_row()
        if row is None:
            return False
        node: Node = row.get_item().node
        name = Gdk.keyval_name(keyval)
        can = D.expandable(node.info)
        if name in ("Right", "KP_Right", "plus", "KP_Add"):
            if can is False:
                return True
            if not row.get_expanded():
                row.set_expanded(True)
                if node.keys is not None:  # already loaded: no loading announcement
                    self.announce(_children_text(len(node.keys)))
            elif name in ("Right", "KP_Right") and node.keys:
                self.focus_row(row.get_child_row(0))
            return True
        if name in ("Left", "KP_Left", "minus", "KP_Subtract"):
            if row.get_expanded():
                row.set_expanded(False)
                self.announce(_("collapsed"))
            elif name in ("Left", "KP_Left") and row.get_parent() is not None:
                self.focus_row(row.get_parent())
            return True
        if name in ("Return", "KP_Enter"):
            self._on_tree_activate(self.listview, row.get_position())
            return True
        ch = chr(Gdk.keyval_to_unicode(keyval)) if Gdk.keyval_to_unicode(keyval) else ""
        if ch and ch.isprintable() and not ch.isspace():
            self._typeahead_jump(row, ch)
            return True
        return False

    def _on_tree_activate(self, _lv, position: int) -> None:
        row = self.tree_model.get_row(position)
        if row is None:
            return
        node = row.get_item().node
        if D.expandable(node.info) is False:
            self.focus_zone(1)
        else:
            row.set_expanded(not row.get_expanded())

    def _typeahead_jump(self, row: Gtk.TreeListRow, ch: str) -> None:
        now = time.monotonic()
        if now - self._typeahead_time > 1.0:
            self._typeahead = ""
        self._typeahead_time = now
        self._typeahead += ch.lower()
        buf = self._typeahead
        cycling = len(set(buf)) == 1  # same letter repeated: go to the next one
        prefix = buf[0] if cycling else buf
        node = row.get_item().node
        parent = node.parent
        if parent is None or not parent.keys:
            return
        keys = parent.keys
        n = len(keys)
        cur = parent.index_of(node.key) or 0
        start = cur + 1 if (cycling or len(buf) == 1) else cur
        for off in range(n):
            j = (start + off) % n
            if str(seg_label(keys[j])).lower().startswith(prefix):
                if j != cur:
                    self.focus_row(self._sibling_row(row, j))
                return
        self.announce(_("no name starts with {prefix}").format(prefix=prefix))

    # ------------------------------------------------------------ navigation by path

    def reveal(self, path: Path, record: bool = True) -> None:
        """Expands down to the path (loading as needed) and focuses it."""
        self._reveal_token += 1
        token = self._reveal_token
        cur = self.selected_node()
        origin = cur.path if cur else None
        self._revealing = True

        def fail(msg: str) -> None:
            self._revealing = False
            self.set_status(msg)
            self.announce(msg, assertive=True)

        def go(node: Node, row: Optional[Gtk.TreeListRow], i: int) -> None:
            if token != self._reveal_token:
                return
            if i == len(path):
                self._revealing = False
                if record and origin != path:
                    self.history.jumped(origin)  # only if the jump succeeded
                    self._update_history_buttons()
                self.focus_row(row)
                return
            if node.keys is None:
                if node.loading or row is not None:
                    node.waiters.append(lambda ok: go(node, row, i) if ok else
                                        fail(_("Cannot expand {path}: {error}").format(
                                            path=format_path(node.path), error=node.error)))
                    if row is not None and not row.get_expanded():
                        row.set_expanded(True)
                    self._load_children(node)
                    return
                fail(_("The REPL is not ready yet"))
                return
            if row is not None and not row.get_expanded():
                row.set_expanded(True)
            seg = path[i]
            idx = node.index_of(seg)
            if idx is None:
                where = format_path(node.path) or _("the scope")
                fail(_("“{name}” not found in {where}").format(name=seg_label(seg), where=where))
                return
            child_row = self.tree_model.get_child_row(idx) if row is None else row.get_child_row(idx)
            if child_row is None:
                fail(_("“{name}” could not be shown").format(name=seg_label(seg)))
                return
            go(node.child(idx), child_row, i + 1)

        go(self.root, None, 0)

    def reveal_after_dialog(self, path: Path) -> None:
        """Jump requested from a closing dialog: wait until the main window has
        the focus back, otherwise GTK restores the old focus there."""
        def later():
            self.reveal(path)
            return GLib.SOURCE_REMOVE

        GLib.timeout_add(150, later)

    def _on_path_activate(self, entry: Gtk.Entry) -> None:
        text = entry.get_text().strip()
        if not text:
            return
        try:
            path = parse_path(text)
        except PathSyntaxError as exc:
            self.set_status(str(exc))
            self.announce(str(exc), assertive=True)
            return
        self.reveal(path)

    def focus_path_entry(self) -> None:
        node = self.selected_node()
        self.path_entry.set_text(format_path(node.path) if node else "")
        self.path_entry.grab_focus()

    def go_back(self) -> None:
        cur = self.selected_node()
        p = self.history.back(cur.path if cur else None)
        if p is None:
            self.announce(_("start of history"))
            return
        self._update_history_buttons()
        self.reveal(p, record=False)

    def go_forward(self) -> None:
        cur = self.selected_node()
        p = self.history.forward(cur.path if cur else None)
        if p is None:
            self.announce(_("end of history"))
            return
        self._update_history_buttons()
        self.reveal(p, record=False)

    def _update_history_buttons(self) -> None:
        self.back_btn.set_sensitive(self.history.can_back)
        self.fwd_btn.set_sensitive(self.history.can_forward)

    # ------------------------------------------------------------ zones

    def _zones(self) -> list[Gtk.Widget]:
        return [self.listview, self.details_view, self.cmd_entry, self.output_view]

    def focus_zone(self, i: int) -> None:
        w = self._zones()[i]
        if w is self.listview:
            row = self.selected_row()
            if row is not None:
                self.focus_row(row)
                return
        w.grab_focus()

    def cycle_zone(self, step: int) -> None:
        focus = self.get_focus()
        zones = self._zones()
        cur = -1
        for i, z in enumerate(zones):
            if focus is not None and (focus is z or focus.is_ancestor(z)):
                cur = i
                break
        self.focus_zone((cur + step) % len(zones))

    # ------------------------------------------------------------ node actions

    def show_value(self) -> None:
        node = self.selected_node()
        if node is None or not is_identifier(str(node.path[0])):
            return
        depth = int(self.depth_spin.get_value())
        where = format_path(node.path)

        def done(v, err):
            if err is not None:
                text = "# " + D.field(where, self._error_text(err))
                self.append_output(text)
                self.announce(text)
                return
            text = D.render_value(v)
            self.append_output("# " + _("value of {path} (depth {depth})").format(path=where, depth=depth)
                               + "\n" + text)
            n = text.count("\n") + 1
            self.announce(ngettext("Value shown in the output, {n} line. Control 4 to read it.",
                                   "Value shown in the output, {n} lines. Control 4 to read it.", n))

        self.worker.submit(lambda s: s.show(node.path, depth), done, HIGH,
                           label=_("showing {path}").format(path=where))

    def copy_path(self) -> None:
        node = self.selected_node()
        if node is None:
            return
        text = format_path(node.path)
        self.get_clipboard().set(text)
        self.announce(_("copied: {text}").format(text=text))

    def insert_path(self) -> None:
        node = self.selected_node()
        if node is None:
            return
        pos = self.cmd_entry.get_position()
        self.cmd_entry.grab_focus()
        self.cmd_entry.insert_text(format_path(node.path), pos if pos >= 0 else -1)
        self.cmd_entry.set_position(-1)

    def reload_node(self) -> None:
        """Forgets what is known of the selected node and reads it again from the REPL."""
        row = self.selected_row()
        if row is None:
            return
        node: Node = row.get_item().node
        if row.get_expanded():
            row.set_expanded(False)
        n = len(node.keys) if node.keys else 0
        node.set_keys(None)
        node.error = None
        if node.model is not None and n:
            node.model.items_changed(0, n, 0)
        node.info = None
        node.info_pending = False
        node.item.emit("changed")
        self._want_info(node)
        self._on_selected()
        self.announce(_("{name} reloaded").format(name=seg_spoken(node.key)))

    def cancel(self) -> None:
        what = self.worker.cancel_current()
        if what:
            self.set_status(_("Cancelled: {task}").format(task=what))
            self.announce(_("{task} cancelled").format(task=what), assertive=True)
        elif self.get_focus() is not None and self.get_focus().is_ancestor(self.path_entry):
            self.focus_zone(0)

    # ------------------------------------------------------------ console

    def append_output(self, text: str) -> None:
        buf = self.output_view.get_buffer()
        end = buf.get_end_iter()
        if buf.get_char_count():
            buf.insert(end, "\n")
            end = buf.get_end_iter()
        mark = buf.create_mark(None, end, True)
        buf.insert(end, text)
        # the cursor goes to the start of the new block: Orca reads from there
        buf.place_cursor(buf.get_iter_at_mark(mark))
        self.output_view.scroll_to_mark(mark, 0.0, True, 0.0, 0.0)
        buf.delete_mark(mark)

    def _on_cmd_activate(self, entry: Gtk.Entry) -> None:
        line = entry.get_text().strip()
        if not line:
            return
        entry.set_text("")
        if not self._cmd_history or self._cmd_history[-1] != line:
            self._cmd_history.append(line)
        self._cmd_pos = len(self._cmd_history)
        self.append_output(f"nix-repl> {line}")

        def done(res, err):
            if err is not None:
                msg = self._error_text(err)
                self.append_output(msg)
                self.announce(msg, assertive=True)
                return
            if res.output:
                self.append_output(res.output)
            if res.scope_reset:
                self._set_scope(self.session.scope, reset=True)
            elif res.scope_added:
                self._set_scope(self.session.scope, changed=tuple(res.scope_added))
            spoken = " ".join(res.output.split()) or _("done")  # without line breaks
            if len(spoken) > 300:
                spoken = spoken[:300] + _("… more in the output, control 4")
            if res.scope_added:
                names = ", ".join(res.scope_added[:10])
                if len(res.scope_added) > 10:
                    names += ngettext(" and {n} other", " and {n} others", len(res.scope_added) - 10)
                spoken += ". " + _("Added to scope: {names}").format(names=names)
            self.announce(spoken, assertive=bool(res.error))
            self.set_status(res.error or f"nix-repl> {line}")

        self.worker.submit(lambda s: s.console(line, None), done, HIGH, label=_("command"))

    def _on_cmd_key(self, _ctrl, keyval, _code, state) -> bool:
        name = Gdk.keyval_name(keyval)
        if name not in ("Up", "Down") or not self._cmd_history:
            return False
        if name == "Up":
            self._cmd_pos = max(0, self._cmd_pos - 1)
        else:
            self._cmd_pos = min(len(self._cmd_history), self._cmd_pos + 1)
        text = self._cmd_history[self._cmd_pos] if self._cmd_pos < len(self._cmd_history) else ""
        self.cmd_entry.set_text(text)
        self.cmd_entry.set_position(-1)
        return True

    # ------------------------------------------------------------ secondary windows

    def _dialog(self, title: str) -> Gtk.Window:
        win = Gtk.Window(title=title, transient_for=self, modal=True, default_width=640,
                         default_height=480)
        ctrl = Gtk.ShortcutController()
        ctrl.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("Escape"),
                                           Gtk.CallbackAction.new(lambda *_args: (win.close(), True)[1])))
        win.add_controller(ctrl)
        return win

    def open_help(self) -> None:
        win = self._dialog(_("Keyboard help"))
        view = _text_view(wrap_mode=Gtk.WrapMode.WORD)
        view.get_buffer().set_text(_(HELP_TEXT))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for side in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{side}")(8)
        box.append(_labelled(_("_Shortcuts (Escape to close)"), view, heading=True))
        box.append(_scrolled(view))
        doc = Gtk.Button(label=_("Full _documentation (web browser)"), use_underline=True,
                         halign=Gtk.Align.START)
        doc.connect("clicked", lambda *_args: self.open_documentation(win))
        box.append(doc)
        win.set_child(box)
        win.present()
        view.grab_focus()

    def open_documentation(self, parent: Gtk.Window) -> None:
        """Opens the documentation, in the interface language, in the web browser."""
        def done(launcher, result):
            try:
                launcher.launch_finish(result)
            except GLib.Error as exc:
                msg = _("Cannot open the web browser ({error}). "
                        "The manual is also available with: man nix-repl-browser").format(error=exc.message)
                self.announce(msg, assertive=True)
                return
            self.announce(_("Documentation opened in the web browser"))

        Gtk.UriLauncher.new(_(DOC_URL)).launch(parent, None, done)

    def add_favorite(self) -> None:
        node = self.selected_node()
        if node is None:
            return
        win = self._dialog(_("Add to favorites"))
        win.set_default_size(420, -1)
        entry = Gtk.Entry(text=str(seg_label(node.key)))
        ok = Gtk.Button(label=_("Add"))
        cancel = Gtk.Button(label=_("Cancel"))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for side in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{side}")(8)
        box.append(Gtk.Label(label=D.field(_("Path"), format_path(node.path)), xalign=0, selectable=True))
        box.append(_labelled(_("Favorite _name:"), entry))
        box.append(entry)
        btns = Gtk.Box(spacing=6, halign=Gtk.Align.END)
        btns.append(cancel)
        btns.append(ok)
        box.append(btns)
        win.set_child(box)

        def confirm(*_args):
            name = entry.get_text().strip()
            if not name:
                return
            self.favorites.add(name, node.path)
            win.close()
            self.announce(_("favorite {name} added").format(name=name))

        ok.connect("clicked", confirm)
        entry.connect("activate", confirm)
        cancel.connect("clicked", lambda *_args: win.close())
        win.present()
        entry.grab_focus()

    def open_favorites(self) -> None:
        win = self._dialog(_("Favorites"))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for side in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{side}")(8)
        lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        items = self.favorites.items()
        if not items:
            box.append(Gtk.Label(label=_("No favorites. Ctrl+D adds the selected node."), xalign=0))
        for name, path in items:
            row = _text_row(D.field(name, format_path(path)))
            row.fav = (name, path)
            lb.append(row)
        box.append(_labelled(_("_Favorites (Enter to go there, Delete to remove)"), lb, heading=True))
        box.append(_scrolled(lb))
        win.set_child(box)

        def go(_lb, row):
            win.close()
            self.reveal_after_dialog(row.fav[1])

        def on_key(_c, keyval, _code, _state):
            if Gdk.keyval_name(keyval) != "Delete":
                return False
            row = lb.get_selected_row()
            if row is None:
                return True
            idx = row.get_index()
            self.favorites.remove(row.fav[0])
            lb.remove(row)
            self.announce(_("favorite {name} removed").format(name=row.fav[0]))
            nxt = lb.get_row_at_index(min(idx, max(0, len(self.favorites.items()) - 1)))
            if nxt is not None:
                lb.select_row(nxt)
                nxt.grab_focus()
            return True

        lb.connect("row-activated", go)
        kc = Gtk.EventControllerKey()
        kc.connect("key-pressed", on_key)
        lb.add_controller(kc)
        win.present()
        first = lb.get_row_at_index(0)
        if first is not None:
            lb.select_row(first)
            first.grab_focus()

    def open_search(self) -> None:
        SearchWindow(self).present()


class SearchWindow:
    """Name search, bounded in depth, in small cancellable steps."""

    def __init__(self, browser: BrowserWindow) -> None:
        self.b = browser
        self.win = browser._dialog(_("Search for a name"))
        self.running = False
        self.stopped = False
        self.hits = 0
        self.last_announce = 0.0
        node = browser.selected_node()
        self.start_path = node.path if node is not None else None

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for side in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{side}")(8)
        self.entry = Gtk.Entry()
        self.depth = Gtk.SpinButton.new_with_range(1, 8, 1)
        self.depth.set_value(2)
        self.in_node = Gtk.CheckButton(label=_("Only in the selected node: {path}").format(
            path=format_path(self.start_path) if self.start_path else _("none")))
        self.in_node.set_active(self.start_path is not None)
        self.in_node.set_sensitive(self.start_path is not None)
        go = Gtk.Button(label=_("Search"))
        go.connect("clicked", self.start)
        self.entry.connect("activate", self.start)
        _on_enter(self.depth, self.start)
        self.results = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.results.connect("row-activated", self.activate)
        self.state = Gtk.Label(xalign=0, wrap=True)
        line = Gtk.Box(spacing=6)
        line.append(_labelled(_("_Name containing:"), self.entry))
        line.append(self.entry)
        self.entry.set_hexpand(True)
        line.append(_labelled(_("De_pth:"), self.depth))
        line.append(self.depth)
        line.append(go)
        box.append(line)
        box.append(self.in_node)
        box.append(self.state)
        box.append(_labelled(_("_Results"), self.results, heading=True))
        box.append(_scrolled(self.results))
        self.win.set_child(box)
        self.win.connect("close-request", self._on_close)

    def present(self) -> None:
        self.win.present()
        self.entry.grab_focus()

    def _on_close(self, *_args):
        self.stop()
        return False

    def stop(self) -> None:
        if self.running:
            self.stopped = True
            self.b.worker.cancel_current()

    def start(self, *_args):
        needle = self.entry.get_text().strip()
        if not needle or self.running:
            return
        while (row := self.results.get_row_at_index(0)) is not None:
            self.results.remove(row)
        self.hits = 0
        self.stopped = False
        self.running = True
        self.depth.update()
        depth = int(self.depth.get_value())
        if self.in_node.get_active() and self.start_path:
            roots = [self.start_path]
        else:
            roots = [(n,) for n in self.b.session.scope if is_identifier(n)]
        gen_holder = {}

        def step(session):
            gen = gen_holder.get("g")
            if gen is None:
                gen = gen_holder["g"] = session.search(roots, needle, depth)
            events = []
            t0 = time.monotonic()
            for ev in gen:
                events.append(ev)
                if time.monotonic() - t0 > 0.2 or len(events) > 200:
                    return events, False
            return events, True

        def done(res, err):
            if err is not None:
                self.finish(_("Search stopped") if isinstance(err, ReplCancelled)
                            else _("Search interrupted: {error}").format(error=self.b._error_text(err)))
                return
            events, finished = res
            visited = 0
            for kind, val in events:
                if kind == "hit":
                    self.add_hit(val)
                else:
                    visited = val
            self.state.set_text(_("{results}, {visited}… (Escape to stop)").format(
                results=_results_text(self.hits),
                visited=ngettext("{n} node explored", "{n} nodes explored", visited)))
            now = time.monotonic()
            if now - self.last_announce > 4:
                self.last_announce = now
                self.b.announce(ngettext("{n} result so far", "{n} results so far", self.hits))
            if finished:
                self.finish(_("Search finished"))
            elif self.stopped:
                self.finish(_("Search stopped"))
            else:
                self.b.worker.submit(step, done, NORMAL, label=_("search"))

        self.state.set_text(_("Searching…"))
        self.last_announce = time.monotonic()
        self.b.worker.submit(step, done, NORMAL, label=_("search"))

    def add_hit(self, path: Path) -> None:
        self.hits += 1
        row = _text_row(format_path(path))
        row.path = path
        self.results.append(row)

    def finish(self, how: str) -> None:
        self.running = False
        msg = _("{how}: {results}.").format(how=how, results=_results_text(self.hits))
        if self.hits:
            msg += " " + _("Enter on a result to go there.")
        self.state.set_text(msg)
        self.b.announce(msg)
        first = self.results.get_row_at_index(0)
        if first is not None and self.win.get_visible():
            self.results.select_row(first)
            first.grab_focus()

    def activate(self, _lb, row) -> None:
        self.win.close()
        self.b.reveal_after_dialog(row.path)


# TRANSLATORS: address of the documentation in your language.
DOC_URL = N_("https://github.com/pcressant/nix-repl-browser#readme")

HELP_TEXT = N_("""Nix REPL Browser — keyboard shortcuts

Zones
  F6 / Shift+F6: next / previous zone
  Ctrl+1: tree — Ctrl+2: details — Ctrl+3: command — Ctrl+4: REPL output

Tree
  Up / Down: previous / next node
  Right: expand; if already expanded, go to the first child
  Left: collapse; if already collapsed, go to the parent
  + / -: expand / collapse
  Enter: expand or collapse; on a leaf, go to the details
  Letters: go to the next sibling whose name starts that way
  F5: read the node again from the REPL

Navigation
  Ctrl+L: go to a path, e.g. pkgs.python3Packages.requests
          (special names in quotes, indices in brackets: a."b.c"[0])
  Alt+Left / Alt+Right: back / forward in the jump history
  Ctrl+F: search for a name (bounded depth)
  Ctrl+D: add the node to favorites — Ctrl+B: list of favorites

Values
  Ctrl+P: show the node's value (depth from the Depth field) in the output
  Ctrl+I: insert the node's path into the command
  Ctrl+Shift+C: copy the path

Command (the real nix repl)
  Any nix repl line: x = expr, :l <nixpkgs>, :lf ., :a expr, :t expr, :doc expr, :b expr…
  Up / Down: previous commands
  Defined variables appear in the tree.

Escape: cancel the running evaluation (the session is restored)
Ctrl+Q: quit

Full documentation: the button below, or "man nix-repl-browser" in a terminal.
""")


class BrowserApp(Gtk.Application):
    def __init__(self, worker: Worker, favorites: Favorites, subtitle: str) -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.NON_UNIQUE)
        # Window icon: the one installed under the application id.
        Gtk.Window.set_default_icon_name(APP_ID)
        self.worker = worker
        self.favorites = favorites
        self.subtitle = subtitle
        self.window: Optional[BrowserWindow] = None

    def do_activate(self) -> None:
        if self.window is None:
            self.window = BrowserWindow(self, self.worker, self.favorites, self.subtitle)
            self.worker.on_busy = self.window.on_busy
        self.window.present()

    def do_shutdown(self) -> None:
        self.worker.stop()
        self.worker.session.repl.close()
        Gtk.Application.do_shutdown(self)


def post_to_gtk(fn: Callable[[], None]) -> None:
    def run():
        fn()
        return GLib.SOURCE_REMOVE

    GLib.idle_add(run)
