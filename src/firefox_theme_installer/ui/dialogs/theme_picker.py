from __future__ import annotations

from PySide6.QtCore import QDate, QLocale, Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QBoxLayout,
    QButtonGroup,
    QComboBox,
    QCompleter,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ...core.catalog import ITEMS_PER_PAGE, SORTS, STORE_SITE, Theme, ThemeCatalog, custom_theme, is_supported_repo_url
from .. import icons, style
from ..context import AppContext
from ..widgets import Spinner, button, card, icon_tile, label, link_label, table_frame
from .theme_detail import ThemeDetailDialog

# table columns and the sort order a click on each one picks
COLUMNS = ("title", "description", "stars", "updated")
SORT_LABELS = {"store": "picker.sort_store", "updated": "picker.sort_updated",
               "stars": "picker.sort_stars", "title": "picker.sort_title"}
NARROW = 720  # below this dialog width the description column is hidden
NARROWER = 560  # ... and the date column too


def load_catalog(cache_file, force, report):
    return ThemeCatalog.load(cache_file, force=force)


class ThemePickerDialog(QDialog):
    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        tr = ctx.tr
        self.ctx = ctx
        self.catalog: ThemeCatalog | None = None
        self.selected: Theme | None = None
        self.page = 1
        self.pages = 1
        saved = ctx.settings.get("picker_sort")
        self.sort_key = saved if saved in SORTS else "store"
        self.sort_desc = False
        self.visible: list[Theme] = []

        self.setWindowTitle(tr("picker.title"))
        self.resize(900, 680)
        self.setMinimumSize(520, 460)
        self.setModal(True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(14)

        lay.addLayout(self._header())
        lay.addWidget(self._filters())
        # the table, the loading card and the custom URL card share one spot
        self.stack = QStackedWidget()
        for page in (self._table(), self._loading_card(), self._custom_card()):
            self.stack.addWidget(page)
        lay.addWidget(self.stack, 1)
        lay.addWidget(self._pager())
        self.message = label("", wrap=True)
        self.message.setStyleSheet(f"color: {style.T.DANGER}; font-weight: 600;")
        self.message.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.message)
        lay.addLayout(self._footer())

        if ctx.catalog is not None:  # opened before in this session: no wait
            self._loaded(ctx.catalog)
        else:
            self.load()
        self.search.setFocus()

    # building blocks -------------------------------------------------
    def _header(self) -> QHBoxLayout:
        """Title, theme count, refresh button and the Store / Custom switch."""
        tr = self.ctx.tr
        head = QHBoxLayout()
        head.setSpacing(14)
        head.addWidget(icon_tile("palette", 40))
        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.addWidget(label(tr("picker.title"), "CardTitle"))
        self.count_label = label("", "Faint")
        titles.addWidget(self.count_label)
        head.addLayout(titles, 1)
        seg = QFrame()
        seg.setObjectName("Segmented")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(3, 3, 3, 3)
        sl.setSpacing(2)
        self.store_tab = button(tr("picker.catalog"), "layers", "segment")
        self.custom_tab = button(tr("picker.custom_checkbox"), "link", "segment")
        self.tabs = QButtonGroup(self)
        for i, b in enumerate((self.store_tab, self.custom_tab)):
            b.setCheckable(True)
            self.tabs.addButton(b, i)
            sl.addWidget(b)
        self.store_tab.setChecked(True)
        self.tabs.idClicked.connect(lambda i: self._toggle_custom(i == 1))
        self.reload_button = button("", "refresh", "icon", tr("home.recheck"))
        self.reload_button.clicked.connect(lambda: self.load(force=True))
        head.addWidget(self.reload_button)
        head.addWidget(seg)
        return head

    def _filters(self) -> QFrame:
        """Search box and tag filter."""
        tr = self.ctx.tr
        self.filters = QFrame()
        # search on the left, tag and sort boxes on the right; stacked in narrow windows
        self.filter_row = top = QBoxLayout(QBoxLayout.LeftToRight, self.filters)
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(10)
        boxes = QHBoxLayout()
        boxes.setSpacing(10)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("picker.search"))
        self.search.setClearButtonEnabled(True)
        self.search.addAction(icons.icon("search", style.T.MUTED, 16), QLineEdit.LeadingPosition)
        self.search.textChanged.connect(self._reset_and_refresh)
        self.tags = QComboBox()
        self.tags.setEditable(True)
        self.tags.setInsertPolicy(QComboBox.NoInsert)
        self.tags.setMinimumWidth(190)
        self.tags.completer().setCompletionMode(QCompleter.PopupCompletion)
        self.tags.completer().setFilterMode(Qt.MatchContains)
        self.tags.currentIndexChanged.connect(self._reset_and_refresh)
        self.tags.lineEdit().editingFinished.connect(self._reset_and_refresh)
        tag_icon = QLabel()
        tag_icon.setPixmap(icons.pixmap("tag", style.T.MUTED, 18))
        tag_icon.setToolTip(tr("picker.tags"))
        self.sort_box = QComboBox()
        self.sort_box.setToolTip(tr("picker.sort"))
        self.sort_box.setAccessibleName(tr("picker.sort"))
        for key in SORTS:
            self.sort_box.addItem(icons.icon("sort", style.T.MUTED, 16), tr(SORT_LABELS[key]), key)
        self.sort_box.setCurrentIndex(SORTS.index(self.sort_key))
        self.sort_box.currentIndexChanged.connect(lambda i: self.set_sort(self.sort_box.itemData(i)))
        top.addWidget(self.search, 1)
        boxes.addWidget(tag_icon)
        boxes.addWidget(self.tags, 1)
        boxes.addWidget(self.sort_box, 1)
        top.addLayout(boxes)
        return self.filters

    def _table(self) -> QFrame:
        """The theme table in its rounded frame."""
        tr = self.ctx.tr
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels([tr.caps(f"picker.col_{c}") for c in COLUMNS])
        self.table.verticalHeader().hide()
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.setCursor(Qt.PointingHandCursor)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Interactive)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        hh.resizeSection(0, 220)
        hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        hh.setSortIndicatorShown(True)
        hh.setSectionsClickable(True)
        hh.sectionClicked.connect(self._sort_clicked)
        self.table.itemSelectionChanged.connect(self._update_select)
        enter = QShortcut(QKeySequence(Qt.Key_Return), self.table, self.accept_selection)
        enter.setContext(Qt.WidgetShortcut)
        self.table.cellDoubleClicked.connect(self._open_detail)
        return table_frame(self.table)

    def _loading_card(self) -> QFrame:
        """Spinner, loading text and Retry."""
        tr = self.ctx.tr
        loading, ll = card()
        ll.addStretch()
        self.spinner = Spinner(40, 4)
        ll.addWidget(self.spinner, 0, Qt.AlignHCenter)
        self.loading_text = label(tr("picker.loading"), "Muted")
        self.loading_text.setAlignment(Qt.AlignCenter)
        self.loading_text.setWordWrap(True)
        ll.addWidget(self.loading_text)
        self.retry_button = button(tr("picker.retry"), "refresh", "secondary")
        self.retry_button.clicked.connect(lambda: self.load(force=True))
        self.retry_button.hide()
        ll.addWidget(self.retry_button, 0, Qt.AlignHCenter)
        ll.addStretch()
        return loading

    def _custom_card(self) -> QFrame:
        """The custom repository URL field."""
        tr = self.ctx.tr
        custom, cl = card(margins=(32, 28, 32, 28), spacing=12)
        cl.addStretch()
        cl.addWidget(icon_tile("link", 52), 0, Qt.AlignHCenter)
        t = label(tr("picker.custom_title"), "CardTitle")
        t.setAlignment(Qt.AlignCenter)
        cl.addWidget(t)
        self.custom_url = QLineEdit()
        self.custom_url.setPlaceholderText("https://github.com/user/theme")
        self.custom_url.addAction(icons.icon("link", style.T.MUTED, 16), QLineEdit.LeadingPosition)
        self.custom_url.returnPressed.connect(self.accept_selection)
        self.custom_url.textChanged.connect(lambda _t: self.message.clear())
        cl.addWidget(self.custom_url)
        hint = label(tr("picker.custom_supported"), "Faint", wrap=True)
        hint.setAlignment(Qt.AlignCenter)
        cl.addWidget(hint)
        cl.addStretch()
        return custom

    def _pager(self) -> QFrame:
        """Double-click hint and page buttons."""
        tr = self.ctx.tr
        self.pager = QFrame()
        pag = QHBoxLayout(self.pager)
        pag.setContentsMargins(0, 0, 0, 0)
        self.hint = label(tr("picker.detail_hint"), "Faint")
        pag.addWidget(self.hint)
        pag.addStretch()
        self.prev_button = button("", "chevron-left", "icon", tr("picker.prev"))
        self.prev_button.clicked.connect(lambda: self._go(self.page - 1))
        self.page_label = label("", "Muted")
        self.next_button = button("", "chevron-right", "icon", tr("picker.next"))
        self.next_button.clicked.connect(lambda: self._go(self.page + 1))
        pag.addWidget(self.prev_button)
        pag.addWidget(self.page_label)
        pag.addWidget(self.next_button)
        return self.pager

    def _footer(self) -> QHBoxLayout:
        """Cancel and Select."""
        tr = self.ctx.tr
        foot = QHBoxLayout()
        credit = link_label(tr("picker.credit"), {"store": ("FirefoxCSS-Store", STORE_SITE)})
        credit.setWordWrap(False)
        foot.addWidget(credit)
        foot.addStretch()
        cancel = button(tr("picker.cancel"), kind="ghost")
        cancel.clicked.connect(self.reject)
        self.select_button = button(tr("picker.select"), "check", "primary")
        self.select_button.clicked.connect(self.accept_selection)
        foot.addWidget(cancel)
        foot.addWidget(self.select_button)
        return foot

    # loading -----------------------------------------------------------
    def load(self, force: bool = False):
        self.reload_button.setEnabled(False)
        self.message.clear()
        self.retry_button.hide()
        self.loading_text.setText(self.ctx.tr("picker.loading"))
        self.loading_text.setStyleSheet("")
        self.spinner.show()
        self.spinner.start()
        if not self.custom_tab.isChecked():
            self.stack.setCurrentIndex(1)
        self._update_select()
        self.ctx.run(load_catalog, self.ctx.platform.catalog_file, force,
                     on_done=self._loaded, on_error=self._load_failed)

    def _loaded(self, catalog: ThemeCatalog):
        self.reload_button.setEnabled(True)
        self.spinner.stop()
        self.catalog = catalog
        self.ctx.catalog = catalog
        self.tags.blockSignals(True)
        self.tags.clear()
        self.tags.addItem(self.ctx.tr("picker.all_tags"), "")
        for tag in catalog.all_tags():
            self.tags.addItem(tag, tag)
        self.tags.blockSignals(False)
        if not self.custom_tab.isChecked():
            self.stack.setCurrentIndex(0)
        self.refresh()

    def _load_failed(self, error: str):
        tr = self.ctx.tr
        self.reload_button.setEnabled(True)
        self.spinner.stop()
        self.spinner.hide()
        self.loading_text.setText(f"{tr('picker.no_themes')}\n\n{tr('picker.retry_failed')} {error}")
        self.loading_text.setStyleSheet(f"color: {style.T.DANGER};")
        self.retry_button.show()
        self._update_select()

    # filtering / paging ------------------------------------------------
    def _tag(self) -> str:
        text = self.tags.currentText().strip()
        if not text or text == self.ctx.tr("picker.all_tags"):
            return ""
        return text

    def _reset_and_refresh(self, *_):
        self.page = 1
        self.refresh()

    def _go(self, page: int):
        self.page = page
        self.refresh()

    def _sort_clicked(self, col: int):
        key = COLUMNS[col]
        if key == self.sort_key:
            self.sort_desc = not self.sort_desc  # a second click flips the order
            self.refresh()
        else:
            self.set_sort(key)

    def set_sort(self, key: str):
        self.sort_key, self.sort_desc = key, False
        if key in SORTS:
            self.ctx.settings.set("picker_sort", key)
            self.sort_box.blockSignals(True)
            self.sort_box.setCurrentIndex(SORTS.index(key))
            self.sort_box.blockSignals(False)
        self.page = 1
        self.refresh()

    def resizeEvent(self, event):  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        if not hasattr(self, "table"):
            return
        width = event.size().width()
        narrow = width < NARROW
        self.table.setColumnHidden(1, narrow)
        self.table.setColumnHidden(3, width < NARROWER)
        # the title takes the room the description leaves
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch if narrow else QHeaderView.Interactive)
        if not narrow:
            self.table.horizontalHeader().resizeSection(0, 220)
        self.filter_row.setDirection(QBoxLayout.TopToBottom if narrow else QBoxLayout.LeftToRight)
        self.hint.setVisible(not narrow)

    def refresh(self):
        if not self.catalog:
            return
        tr = self.ctx.tr
        themes = self.catalog.filter(self.search.text(), self._tag())
        themes = self.catalog.sort(themes, self.sort_key, self.sort_desc)
        self.visible, self.pages, self.page = ThemeCatalog.paginate(themes, self.page, ITEMS_PER_PAGE)
        header = self.table.horizontalHeader()
        if self.sort_key in COLUMNS:
            # stars and dates count down first, names and descriptions up
            down = (self.sort_key in ("stars", "updated")) != self.sort_desc
            header.setSortIndicatorShown(True)
            header.setSortIndicator(COLUMNS.index(self.sort_key), Qt.DescendingOrder if down else Qt.AscendingOrder)
        else:
            header.setSortIndicatorShown(False)  # the store's own order
        self.table.setRowCount(len(self.visible))
        for row, theme in enumerate(self.visible):
            title = QTableWidgetItem(theme.title)
            title.setToolTip(theme.link)
            font = title.font()
            font.setBold(True)
            title.setFont(font)
            desc = QTableWidgetItem(theme.description.replace("\n", " "))
            desc.setToolTip(theme.description)
            desc.setForeground(QColor(style.T.MUTED))
            stars = QTableWidgetItem(f"{theme.stars:,}" if theme.stars is not None else "")
            stars.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            stars.setForeground(QColor(style.T.MUTED))
            if theme.stars is not None:
                stars.setIcon(icons.icon("star", style.ORANGE, 14))
            updated = QTableWidgetItem(self._date(theme))
            updated.setForeground(QColor(style.T.MUTED))
            if theme.accessible is False:
                title.setForeground(QColor(style.T.FAINT))
                title.setIcon(icons.icon("alert", style.T.WARNING, 14))
                title.setToolTip(tr("picker.unreachable"))
            for col, item in enumerate((title, desc, stars, updated)):
                self.table.setItem(row, col, item)
        self.page_label.setText(tr("picker.page", page=self.page, pages=self.pages))
        self.count_label.setText(tr("picker.count", count=len(themes)))
        self.prev_button.setEnabled(self.page > 1)
        self.next_button.setEnabled(self.page < self.pages)
        # An empty search result is not a connection problem.
        self.message.setText("" if themes else tr("picker.no_match" if self.catalog.themes else "picker.no_themes"))
        self._update_select()

    def _date(self, theme: Theme) -> str:
        date = theme.updated_date
        if date is None:
            return ""
        return QLocale(self.ctx.tr.lang).toString(QDate(date.year, date.month, date.day), QLocale.ShortFormat)

    def _update_select(self):
        tr = self.ctx.tr
        if self.custom_tab.isChecked():
            self.select_button.setText(tr("picker.custom_select"))
            self.select_button.setEnabled(True)
        else:
            self.select_button.setText(tr("picker.select"))
            self.select_button.setEnabled(bool(self.catalog) and bool(self.table.selectedItems()))

    def _current_theme(self) -> Theme | None:
        rows = self.table.selectionModel().selectedRows()
        if rows and rows[0].row() < len(self.visible):
            return self.visible[rows[0].row()]
        return None

    def _open_detail(self, row: int, _col: int):
        if row < len(self.visible):
            ThemeDetailDialog(self.ctx, self.visible[row], self).exec()

    def _toggle_custom(self, on: bool):
        (self.custom_tab if on else self.store_tab).setChecked(True)
        self.filters.setVisible(not on)
        self.pager.setVisible(not on)
        self.message.clear()
        if on:
            self.stack.setCurrentIndex(2)
            self.custom_url.setFocus()
        else:
            self.stack.setCurrentIndex(0 if self.catalog else 1)
            self.refresh()
        self._update_select()

    def accept_selection(self):
        tr = self.ctx.tr
        if self.custom_tab.isChecked():
            url = self.custom_url.text().strip()
            if not url:
                self.message.setText(tr("picker.custom_empty"))
                return
            if not is_supported_repo_url(url):
                self.message.setText(tr("picker.custom_invalid"))
                return
            self.selected = custom_theme(url)
        else:
            self.selected = self._current_theme()
            if self.selected is None:
                return
        self.accept()
