"""
PoE2 Trade Alert - so avisa, nunca compra.

Cada busca abre a pagina real do trade2 num navegador embutido logado na sua
conta secundaria e liga o Live Search do proprio site. O app observa os itens
novos, filtra pelo seu preco maximo e te avisa. Para comprar, um botao/atalho
abre a busca no SEU navegador (onde esta a conta principal).
"""
import base64
import csv
import ctypes
import ctypes.wintypes as wt
import gzip
import json
import os
import re
import sys
import threading
import time
import urllib.request
from urllib.parse import quote, unquote, urlencode

os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS",
    "--disable-background-timer-throttling --disable-renderer-backgrounding "
    "--disable-backgrounding-occluded-windows",
)

from PySide6.QtCore import QDateTime, QEvent, QObject, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QBrush, QColor, QDesktopServices, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineScript
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QFormLayout, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
    QAbstractSpinBox, QPlainTextEdit, QPushButton, QSpinBox, QSplitter, QSystemTrayIcon, QTableWidget,
    QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

try:
    import winsound
except ImportError:  # fora do Windows
    winsound = None

APP_NAME = "PoE2 Trade Assistant"
BASE = "https://www.pathofexile.com"
DATA_DIR = os.path.join(os.getenv("APPDATA") or os.path.expanduser("~"), "PoE2TradeAlert")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
HISTORY_PATH = os.path.join(DATA_DIR, "historico.csv")
URL_RE = re.compile(r"/trade2/search/poe2/([^/?#]+)/([^/?#]+)")
ID_RE = re.compile(r"^[A-Za-z0-9_\-%+=.]{4,}$")
STALE_SECONDS = 120  # aba sem dar sinal de vida por isso -> recarrega
HOTKEYS = [f"F{i}" for i in range(1, 13)]
NINJA = "https://poe.ninja/poe2/api/economy"
NINJA_UA = "PoE2TradeAlert/1.0 (uso pessoal; app desktop de alerta de trade)"
NINJA_EVERY_MS = 30 * 60 * 1000  # o poe.ninja atualiza ~1x/hora; 30 min basta

GOLD = "#c8902e"
SOUNDS = {  # nome na tela -> como tocar
    "Padrão": ("alias", "SystemExclamation"),
    "Sino": ("alias", "SystemAsterisk"),
    "Pergunta": ("alias", "SystemQuestion"),
    "Alerta forte": ("alias", "SystemHand"),
    "Bipe agudo": ("beep", [(1400, 90), (1400, 90)]),
    "Bipe grave": ("beep", [(500, 180)]),
    "Subida": ("beep", [(700, 80), (1000, 80), (1400, 120)]),
    "Mudo": ("none", None),
}
DEAL_SOUND = ("beep", [(1000, 70), (1400, 70), (1800, 70), (1400, 70), (1800, 140)])

STYLE = f"""
QWidget {{ background:#16161a; color:#e6e1d6; font-family:"Segoe UI"; font-size:10pt; }}
QMainWindow, QDialog {{ background:#16161a; }}
QFrame#card {{ background:#1f1f25; border:1px solid #2e2e36; border-radius:8px; }}
QLabel#title {{ color:{GOLD}; font-weight:bold; font-size:11pt; background:transparent; }}
QLabel#muted {{ color:#8a857b; background:transparent; }}
QLabel {{ background:transparent; }}
QLineEdit, QSpinBox, QComboBox {{
  background:#26262e; border:1px solid #3a3a44; border-radius:5px; padding:4px 6px; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border:1px solid {GOLD}; }}
QLineEdit[readOnly="true"] {{ color:#a8a296; background:#1c1c22; }}
QPushButton {{
  background:#2a2a33; border:1px solid #3a3a44; border-radius:6px; padding:5px 12px; }}
QPushButton:hover {{ border:1px solid {GOLD}; }}
QPushButton:pressed {{ background:#33333d; }}
QPushButton:disabled {{ color:#666; }}
QPushButton#primary {{ background:{GOLD}; color:#111; border:none; font-weight:bold; padding:7px 16px; }}
QPushButton#primary:hover {{ background:#dba443; }}
QPushButton#paused {{ background:#7a2e2e; border:1px solid #a54040; font-weight:bold; }}
QCheckBox {{ spacing:7px; background:transparent; }}
QCheckBox::indicator, QListWidget::indicator {{
  width:13px; height:13px; border:1px solid #55524b; border-radius:3px; background:#1c1c22; }}
QCheckBox::indicator:hover, QListWidget::indicator:hover {{ border:1px solid {GOLD}; }}
QCheckBox::indicator:checked, QListWidget::indicator:checked {{ background:{GOLD}; border:1px solid {GOLD}; }}
QComboBox::drop-down {{ border:none; width:18px; }}
QComboBox QAbstractItemView {{ background:#22222a; border:1px solid #3a3a44; selection-background-color:#3a3022; }}
QScrollBar:vertical {{ background:#16161a; width:10px; margin:0; }}
QScrollBar::handle:vertical {{ background:#33333d; border-radius:5px; min-height:30px; }}
QScrollBar::handle:vertical:hover {{ background:#4a4436; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height:0; width:0; }}
QScrollBar:horizontal {{ background:#16161a; height:10px; }}
QScrollBar::handle:horizontal {{ background:#33333d; border-radius:5px; min-width:30px; }}
QListWidget, QTableWidget {{
  background:#1b1b21; border:1px solid #2e2e36; border-radius:6px; alternate-background-color:#202027; }}
QListWidget::item {{ padding:6px 4px; }}
QListWidget::item:selected, QTableWidget::item:selected {{ background:#3a3022; color:#fff; }}
QHeaderView::section {{ background:#24242c; color:{GOLD}; border:none; padding:5px; font-weight:bold; }}
QTabWidget::pane {{ border:1px solid #2e2e36; border-radius:6px; }}
QTabBar::tab {{ background:#22222a; padding:6px 14px; border-top-left-radius:6px; border-top-right-radius:6px; margin-right:2px; }}
QTabBar::tab:selected {{ background:#2e2a22; color:{GOLD}; }}
QSplitter::handle {{ background:#16161a; }}
QStatusBar {{ background:#121215; color:#b8b2a6; }}
QMenu {{ background:#22222a; border:1px solid #3a3a44; }}
QMenu::item:selected {{ background:#3a3022; }}
QToolTip {{ background:#26262e; color:#e6e1d6; border:1px solid {GOLD}; }}
"""


# ---------------------------------------------------------------- utilidades
def resource(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def load_config():
    cfg = {"league": "Standard", "sound": True, "hotkey": "F9", "on_top": False,
           "auto_open": False, "rate_ex": "", "rate_chaos": "", "ninja_auto": True,
           "deal_pct": 50, "searches": []}
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg):
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG_PATH)


def parse_search(text):
    """Aceita o link completo da busca ou so o ID. Retorna (liga|None, id)."""
    text = text.strip()
    m = URL_RE.search(text)
    if m:
        return unquote(m.group(1)), m.group(2)
    if ID_RE.match(text):
        return None, text
    return None, None


def search_url(league, s):
    """O link exato que voce colou, so trocando a liga e sem o /live."""
    url = s.get("url") or f"{BASE}/trade2/search/poe2/{quote(league)}/{s['id']}"
    url = re.split(r"[?#]", url)[0].rstrip("/")
    if url.endswith("/live"):
        url = url[:-5]
    return URL_RE.sub(lambda m: f"/trade2/search/poe2/{quote(league)}/{m.group(2)}", url)


def seller_search_url(url, account):
    """A mesma busca, filtrada pela conta do vendedor: mostra so o(s) anuncio(s) dele.
    Funciona com os links novos do trade2 (que comecam com H4sI). None se nao der."""
    if not url or not account:
        return None
    m = URL_RE.search(url)
    if not m:
        return None
    sid = unquote(m.group(2))
    if not sid.startswith("H4sI"):
        return None
    try:
        raw = base64.b64decode(sid.replace("-", "+").replace("_", "/") + "=" * (-len(sid) % 4))
        state = json.loads(gzip.decompress(raw))
    except Exception:
        return None
    q = state.get("query", state) if isinstance(state, dict) else None
    if not isinstance(q, dict):
        return None
    tf = q.setdefault("filters", {}).setdefault("trade_filters", {})
    tf.setdefault("filters", {})["account"] = {"input": account}
    tf["disabled"] = False
    blob = gzip.compress(json.dumps(state, separators=(",", ":")).encode("utf-8"), mtime=0)
    new_id = base64.urlsafe_b64encode(blob).decode("ascii").rstrip("=")
    return url[:m.start(2)] + new_id + url[m.end(2):]


def to_float(text):
    try:
        v = float(str(text).replace(",", ".").strip())
        return v if v > 0 else None
    except ValueError:
        return None


# palavra no anuncio -> pedaco do id da moeda (usado se o poe.ninja nao trouxer o nome)
CUR_ALIASES = [
    ("mirror", "mirror"), ("divine", "divine"), ("exalt", "exalted"), ("chaos", "chaos"),
    ("augment", "aug"), ("transmut", "transmute"), ("alchemy", "alch"), ("regal", "regal"),
    ("annul", "annul"), ("vaal", "vaal"), ("chance", "chance"), ("gemcutter", "gcp"),
    ("bauble", "bauble"), ("artificer", "artificer"), ("jeweller", "jeweller"),
    ("fracturing", "fracturing"), ("hinekora", "hinekora"), ("blacksmith", "whetstone"),
    ("armourer", "scrap"), ("scroll of wisdom", "wisdom"),
]


def parse_amount(text):
    m = re.search(r"(\d+(?:[.,]\d+)?)(?:\s*/\s*(\d+(?:[.,]\d+)?))?", text)
    if not m:
        return None
    amount = float(m.group(1).replace(",", "."))
    if m.group(2):  # ex.: 1/2
        amount /= float(m.group(2).replace(",", ".")) or 1
    return amount


def currency_value(table, price_text="", cur_id=""):
    """Quanto 1 unidade da moeda do anuncio vale em divines, ou None."""
    if not table:
        return None
    cur_id = (cur_id or "").lower()
    if cur_id and cur_id in table:
        return table[cur_id]
    t = (price_text or "").lower()
    # 1) nome completo vindo do poe.ninja (o mais longo primeiro: "greater exalted" antes de "exalted")
    for key in sorted((k for k in table if " " in k), key=len, reverse=True):
        if key in t:
            return table[key]
    # 2) palavra-chave -> id
    for word, frag in CUR_ALIASES:
        if word in t:
            cands = sorted((k for k in table if " " not in k and frag in k), key=len)
            if cands:
                return table[cands[0]]
    return None


def price_in_div(price_text, table, cur_id=""):
    """'5 × Mirror of Kalandra' -> valor em divines. None se nao der para saber."""
    amount = parse_amount((price_text or "").lower())
    unit = currency_value(table, price_text, cur_id)
    if amount is None or unit is None:
        return None
    return amount * unit

def reference_div(prices, table):
    """Preco de referencia da busca: mediana dos 10 anuncios mais baratos (em divines).
    None se houver menos de 3 precos conhecidos."""
    vals = sorted(d for d in (price_in_div(p, table, c) for p, c in (prices or [])) if d)
    vals = vals[:10]
    if len(vals) < 3:
        return None
    mid = len(vals) // 2
    return vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2

def fmt_max(v):
    return ("%g" % v) if v else ""


CURRENCIES = ["Divine", "Exalted", "Chaos"]
CUR_SHORT = {"Divine": "div", "Exalted": "ex", "Chaos": "chaos"}


def search_max(s):
    """(valor, moeda) do maximo da busca. Compativel com configs antigas (max_div)."""
    if s.get("max_value"):
        return s["max_value"], s.get("max_cur", "Divine")
    if s.get("max_div"):
        return s["max_div"], "Divine"
    return None, None


def max_in_div(s, table):
    value, cur = search_max(s)
    if not value:
        return None
    unit = currency_value(table, cur)
    return value * unit if unit is not None else None


_DOTS = {}


def dot_icon(color):
    """Bolinha de status colorida (no lugar de emojis)."""
    if color not in _DOTS:
        pm = QPixmap(14, 14)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        p.drawEllipse(2, 2, 10, 10)
        p.end()
        _DOTS[color] = QIcon(pm)
    return _DOTS[color]


class DarkTitleBars(QObject):
    """Deixa a barra de titulo das janelas escura no Windows 10/11."""
    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Show and isinstance(obj, QWidget) and obj.isWindow() \
                and sys.platform.startswith("win") and not obj.property("_dark"):
            obj.setProperty("_dark", True)
            try:
                hwnd = int(obj.winId())
                val = ctypes.c_int(1)
                for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (novo / antigo)
                    if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                            hwnd, attr, ctypes.byref(val), ctypes.sizeof(val)) == 0:
                        break
            except Exception:
                pass
        return False


def play_sound(kind):
    """Toca sem travar a janela."""
    if not winsound or not kind or kind[0] == "none":
        return
    mode, data = kind
    if mode == "alias":
        try:
            winsound.PlaySound(data, winsound.SND_ALIAS | winsound.SND_ASYNC)
        except RuntimeError:
            pass
    elif mode == "beep":
        def run():
            for freq, ms in data:
                try:
                    winsound.Beep(freq, ms)
                except RuntimeError:
                    return
        threading.Thread(target=run, daemon=True).start()


def make_icon():
    if os.path.exists(resource("icon.png")):
        return QIcon(resource("icon.png"))
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(GOLD))
    p.setPen(Qt.NoPen)
    p.drawEllipse(4, 4, 56, 56)
    p.setBrush(QColor("#1b1b1b"))
    p.drawEllipse(20, 20, 24, 24)
    p.end()
    return QIcon(pm)


def card(title=None):
    """Caixa arredondada com titulo opcional. Retorna (frame, layout_do_conteudo)."""
    f = QFrame()
    f.setObjectName("card")
    outer = QVBoxLayout(f)
    outer.setContentsMargins(10, 8, 10, 8)
    outer.setSpacing(6)
    if title:
        t = QLabel(title)
        t.setObjectName("title")
        outer.addWidget(t)
    inner = QHBoxLayout()
    inner.setSpacing(8)
    outer.addLayout(inner)
    return f, inner


def muted(text=""):
    lb = QLabel(text)
    lb.setObjectName("muted")
    return lb


# ---------------------------------------------------------------- poe.ninja
def _ninja_get(path, params=None):
    url = f"{NINJA}/{path}" + (f"?{urlencode(params)}" if params else "")
    req = urllib.request.Request(url, headers={"User-Agent": NINJA_UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def ninja_rates(app_league):
    """Retorna (liga_usada, tabela) onde tabela = {id ou nome da moeda: valor em divines}."""
    leagues = _ninja_get("leagues")
    if not leagues:
        raise RuntimeError("poe.ninja não retornou ligas")
    want = (app_league or "").strip().lower()
    chosen = next((lg for lg in leagues
                   if want and want in (str(lg.get("id", "")).lower(), str(lg.get("name", "")).lower())),
                  None)
    if chosen is None:
        raise RuntimeError(f"liga “{app_league}” não encontrada no poe.ninja "
                           f"(disponíveis: {', '.join(str(lg.get('name')) for lg in leagues)})")
    data = _ninja_get("exchange/current/overview", {"league": chosen["id"], "type": "Currency"})
    core = data.get("core", {})
    primary = str(core.get("primary", "")).lower()
    names = {}
    for src in (data.get("items", []), core.get("items", [])):
        for i in src if isinstance(src, list) else []:
            if isinstance(i, dict) and i.get("id") and i.get("name"):
                names[str(i["id"]).lower()] = str(i["name"]).lower()
    values = {str(ln.get("id", "")).lower(): float(ln["primaryValue"])
              for ln in data.get("lines", []) if ln.get("primaryValue")}
    if primary:
        values.setdefault(primary, 1.0)

    div_key = "divine" if "divine" in values else next(
        (k for k in sorted(values, key=len) if "divine" in k or "divine" in names.get(k, "")), None)
    if not div_key:
        raise RuntimeError("não achei a Divine na resposta do poe.ninja")
    div_in_primary = values[div_key]
    table = {}
    for k, v in values.items():
        table[k] = v / div_in_primary
        if names.get(k):
            table[names[k]] = v / div_in_primary
    return chosen.get("name") or chosen["id"], table


class NinjaWorker(QThread):
    done = Signal(object)  # (liga, tabela) ou Exception

    def __init__(self, league):
        super().__init__()
        self.league = league

    def run(self):
        try:
            self.done.emit(ninja_rates(self.league))
        except Exception as e:  # rede, formato, liga...
            self.done.emit(e)


# ---------------------------------------------------------------- atalho global
class GlobalHotkey(QThread):
    """Atalho global do Windows (funciona com o jogo em foco). So dispara quando VOCE aperta."""
    pressed = Signal()

    def __init__(self, key_name):
        super().__init__()
        self.vk = 0x70 + HOTKEYS.index(key_name)
        self.tid = 0
        self.ok = False

    def run(self):
        if not sys.platform.startswith("win"):
            return
        user32 = ctypes.windll.user32
        self.tid = ctypes.windll.kernel32.GetCurrentThreadId()
        self.ok = bool(user32.RegisterHotKey(None, 1, 0x4000, self.vk))  # MOD_NOREPEAT
        if not self.ok:
            return
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312:  # WM_HOTKEY
                self.pressed.emit()
        user32.UnregisterHotKey(None, 1)

    def stop(self):
        if self.tid:
            ctypes.windll.user32.PostThreadMessageW(self.tid, 0x0012, 0, 0)  # WM_QUIT
        self.wait(1000)


# ---------------------------------------------------------------- web
class TradePage(QWebEnginePage):
    def __init__(self, profile, on_message, parent=None):
        super().__init__(profile, parent)
        self.on_message = on_message

    def javaScriptConsoleMessage(self, level, message, line, source):
        if message.startswith("TM2:"):
            try:
                self.on_message(json.loads(message[4:]))
            except ValueError:
                pass

    def createWindow(self, _type):
        return None  # ignora popups


class SearchView(QWebEngineView):
    def __init__(self, search, profile, window):
        super().__init__()
        self.search = search
        self.window_ = window
        self.closed = False
        self.last_seen = time.time()
        self.status = {}
        page = TradePage(profile, self._on_message, self)
        page.setAudioMuted(True)
        self.setPage(page)

    def _on_message(self, msg):
        if self.closed:
            return
        self.last_seen = time.time()
        if msg.get("type") == "status":
            self.status = msg
            self.window_.update_status(self)
        elif msg.get("type") == "alert":
            self.window_.on_alert(self, msg)

    def start(self, league):
        self.status = {}
        self.last_seen = time.time()
        self.load(QUrl.fromEncoded(search_url(league, self.search).encode()))

    def shutdown(self):
        self.closed = True
        self.stop()
        self.page().setUrl(QUrl("about:blank"))
        self.deleteLater()


# ---------------------------------------------------------------- dialogos
class SearchDialog(QDialog):
    def __init__(self, parent, s=None):
        super().__init__(parent)
        self.setWindowTitle("Editar busca" if s else "Nova busca")
        self.name = QLineEdit(s["name"] if s else "")
        self.name.setPlaceholderText("ex.: Mageblood barato")
        self.link = QLineEdit(s.get("url", "") if s else "")
        self.link.setPlaceholderText("Cole aqui o link da busca do trade2")
        value, cur = search_max(s or {})
        self.max = QLineEdit(fmt_max(value))
        self.max.setPlaceholderText("vazio = sem limite")
        self.max_cur = QComboBox()
        self.max_cur.addItems(CURRENCIES)
        self.max_cur.setCurrentText(cur or "Divine")
        self.max_cur.setToolTip("O app converte os anúncios para essa moeda usando a cotação.")
        mrow = QHBoxLayout()
        mrow.addWidget(self.max, 1)
        mrow.addWidget(self.max_cur)
        self.sound = QComboBox()
        self.sound.addItems(list(SOUNDS))
        self.sound.setCurrentText((s or {}).get("sound", "Padrão"))
        listen = QPushButton("Ouvir")
        listen.clicked.connect(lambda: play_sound(SOUNDS[self.sound.currentText()]))
        srow = QHBoxLayout()
        srow.addWidget(self.sound, 1)
        srow.addWidget(listen)

        form = QFormLayout(self)
        form.setSpacing(10)
        form.setContentsMargins(16, 16, 16, 12)
        form.addRow("Nome", self.name)
        form.addRow("Link", self.link)
        form.addRow("Preço máximo", mrow)
        form.addRow("Som do alerta", srow)
        if s:
            self.link.setReadOnly(True)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setObjectName("primary")
        bb.button(QDialogButtonBox.Ok).setText("Salvar")
        bb.button(QDialogButtonBox.Cancel).setText("Cancelar")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)
        self.resize(640, 0)

    def max_fields(self):
        v = to_float(self.max.text())
        return {"max_value": v, "max_cur": self.max_cur.currentText() if v else None, "max_div": None}


class LoginWindow(QDialog):
    def __init__(self, profile, parent):
        super().__init__(parent)
        self.setWindowTitle("Entrar na conta secundária")
        view = QWebEngineView(self)
        view.setPage(QWebEnginePage(profile, view))
        view.load(QUrl(BASE + "/login"))
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Faça login com a conta SECUNDÁRIA. Quando terminar, feche esta janela."))
        lay.addWidget(view)
        self.resize(1000, 750)


# ---------------------------------------------------------------- janela
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = load_config()
        self.views = {}  # id -> SearchView
        self.last_alert = None  # (search_id, item_id, conta, url do perfil)
        self.hotkey = None
        self.ninja_worker = None
        self.filtered = 0
        self.paused = False
        self.icon = make_icon()
        self.setWindowIcon(self.icon)
        self.setWindowTitle(APP_NAME)

        os.makedirs(DATA_DIR, exist_ok=True)
        self.profile = QWebEngineProfile("poe2tradealert", self)
        self.profile.setPersistentStoragePath(os.path.join(DATA_DIR, "web"))
        self.profile.setCachePath(os.path.join(DATA_DIR, "cache"))
        self.profile.setPersistentCookiesPolicy(QWebEngineProfile.ForcePersistentCookies)
        ua = re.sub(r"\s*QtWebEngine/\S+", "", self.profile.httpUserAgent())
        self.profile.setHttpUserAgent(ua)
        script = QWebEngineScript()
        script.setName("tm2-watcher")
        with open(resource("watcher.js"), encoding="utf-8") as f:
            script.setSourceCode(f.read())
        script.setInjectionPoint(QWebEngineScript.DocumentReady)
        script.setWorldId(QWebEngineScript.MainWorld)
        script.setRunsOnSubFrames(False)
        self.profile.scripts().insert(script)

        self._build_ui()
        self.tray = QSystemTrayIcon(self.icon, self)
        self.tray.setToolTip(APP_NAME)
        self.tray.activated.connect(lambda *_: (self.showNormal(), self.activateWindow()))
        self.tray.messageClicked.connect(lambda: self.open_alert())
        self.tray.show()

        for s in self.cfg["searches"]:
            self._add_list_item(s)
            if s.get("enabled", True):
                self._open_view(s)

        self.watchdog = QTimer(self)
        self.watchdog.timeout.connect(self._watchdog)
        self.watchdog.start(30_000)
        self._start_hotkey(self.cfg.get("hotkey", "F9"))

        self.ninja_timer = QTimer(self)
        self.ninja_timer.timeout.connect(self.refresh_ninja)
        self._toggle_ninja(self.ninja_auto.isChecked())

    # ================================================================ UI
    def _build_ui(self):
        # --- cartao: liga e conta
        c_league, l1 = card("Liga e conta")
        self.league = QLineEdit(self.cfg["league"])
        self.league.setMinimumWidth(170)
        self.league.setToolTip("Nome exato da liga, como aparece no site do trade")
        self.league.returnPressed.connect(self.apply_league)
        l1.addWidget(self.league)
        for text, tip, fn in (
            ("Aplicar", "Recarrega todas as buscas nesta liga", self.apply_league),
            ("Entrar na conta", "Login da conta secundária usada pelo app", self.open_login),
        ):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            l1.addWidget(b)

        # --- cartao: cotacao
        c_rate, l2 = card("Cotação")
        l2.addWidget(QLabel("1 divine ="))
        self.rate_ex = QLineEdit(str(self.cfg.get("rate_ex", "")))
        self.rate_ex.setFixedWidth(64)
        self.rate_ex.setPlaceholderText("?")
        l2.addWidget(self.rate_ex)
        l2.addWidget(QLabel("ex  ="))
        self.rate_chaos = QLineEdit(str(self.cfg.get("rate_chaos", "")))
        self.rate_chaos.setFixedWidth(64)
        self.rate_chaos.setPlaceholderText("?")
        l2.addWidget(self.rate_chaos)
        l2.addWidget(QLabel("chaos"))
        for w in (self.rate_ex, self.rate_chaos):
            w.editingFinished.connect(self._save_rates)
        self.ninja_auto = QCheckBox("auto (poe.ninja)")
        self.ninja_auto.setToolTip("Marcado: cotação automática do poe.ninja a cada 30 min.\n"
                                   "Desmarcado: você digita a cotação.")
        self.ninja_auto.setChecked(self.cfg.get("ninja_auto", True))
        self.ninja_auto.toggled.connect(self._toggle_ninja)
        l2.addWidget(self.ninja_auto)
        self.ninja_btn = QPushButton("↻")
        self.ninja_btn.setFixedWidth(34)
        self.ninja_btn.setToolTip("Atualizar a cotação agora")
        self.ninja_btn.clicked.connect(self.refresh_ninja)
        l2.addWidget(self.ninja_btn)
        self.ninja_label = muted()
        l2.addWidget(self.ninja_label)

        # --- cartao: comprar
        c_buy, l3 = card("Comprar")
        l3.addWidget(QLabel("Atalho global:"))
        self.hk_combo = QComboBox()
        self.hk_combo.addItems(HOTKEYS)
        self.hk_combo.setCurrentText(self.cfg.get("hotkey", "F9"))
        self.hk_combo.setToolTip("Funciona mesmo com o jogo em foco.\nEscolha uma tecla que o jogo não usa.")
        self.hk_combo.currentTextChanged.connect(self._change_hotkey)
        l3.addWidget(self.hk_combo)
        self.go_btn = QPushButton()
        self.go_btn.setObjectName("primary")
        self.go_btn.setToolTip("Abre a busca do último alerta no seu navegador e copia o link")
        self.go_btn.clicked.connect(lambda: self.open_alert())
        l3.addWidget(self.go_btn)

        top = QHBoxLayout()
        top.addWidget(c_league)
        top.addWidget(c_rate)
        top.addStretch()
        top.addWidget(c_buy)

        # --- barra de opcoes
        opts = QHBoxLayout()
        self.pause_btn = QPushButton("Pausar avisos")
        self.pause_btn.setToolTip("Silencia som, notificação e abertura automática.\n"
                                  "Os alertas continuam sendo registrados na lista.")
        self.pause_btn.clicked.connect(self.toggle_pause)
        opts.addWidget(self.pause_btn)
        self.sound = QCheckBox("Som")
        self.sound.setChecked(self.cfg.get("sound", True))
        self.sound.toggled.connect(lambda on: self._set_cfg("sound", on))
        opts.addWidget(self.sound)
        self.auto_open = QCheckBox("Abrir navegador sozinho")
        self.auto_open.setToolTip("A cada alerta, abre a busca no seu navegador automaticamente")
        self.auto_open.setChecked(self.cfg.get("auto_open", False))
        self.auto_open.toggled.connect(lambda on: self._set_cfg("auto_open", on))
        opts.addWidget(self.auto_open)
        self.on_top = QCheckBox("Sempre no topo")
        self.on_top.setChecked(self.cfg.get("on_top", False))
        self.on_top.toggled.connect(self._set_on_top)
        opts.addWidget(self.on_top)
        opts.addSpacing(12)
        opts.addWidget(QLabel("Ofertão até"))
        self.deal = QSpinBox()
        self.deal.setRange(0, 100)
        self.deal.setSuffix(" % do máximo")
        self.deal.setSpecialValueText("desligado")
        self.deal.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.deal.setFixedWidth(130)
        self.deal.setValue(int(self.cfg.get("deal_pct", 50)))
        self.deal.setToolTip("Item abaixo dessa % do seu máximo ganha destaque e som especial.\n"
                             "Só vale para buscas com máximo definido.")
        self.deal.valueChanged.connect(lambda v: self._set_cfg("deal_pct", v))
        opts.addWidget(self.deal)
        opts.addStretch()
        for text, tip, fn in (
            ("Histórico", "Abre o arquivo com todos os alertas (CSV, abre no Excel)", self.open_history),
            ("Testar alerta", "Simula um alerta para conferir som e notificação", self.test_alert),
            ("Diagnóstico", "Use se os alertas não chegarem e me mande o resultado", self.diagnostics),
        ):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            opts.addWidget(b)

        # --- buscas
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        head = QHBoxLayout()
        t = QLabel("Buscas")
        t.setObjectName("title")
        head.addWidget(t)
        head.addStretch()
        add = QPushButton("+  Nova busca")
        add.setObjectName("primary")
        add.clicked.connect(self.add_search)
        head.addWidget(add)
        ll.addLayout(head)
        self.list = QListWidget()
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._list_menu)
        self.list.itemChanged.connect(self._item_toggled)
        self.list.itemClicked.connect(self._item_clicked)
        self.list.itemDoubleClicked.connect(lambda it: self._edit_search(it.data(Qt.UserRole)))
        ll.addWidget(self.list)
        ll.addWidget(muted("Caixa ativa/desativa · duplo clique edita · botão direito: mais opções"))

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)

        hsplit = QSplitter(Qt.Horizontal)
        hsplit.addWidget(left)
        hsplit.addWidget(self.tabs)
        hsplit.setSizes([340, 1060])

        # --- alertas
        bottom = QWidget()
        bl = QVBoxLayout(bottom)
        bl.setContentsMargins(0, 0, 0, 0)
        ah = QHBoxLayout()
        t2 = QLabel("Alertas")
        t2.setObjectName("title")
        ah.addWidget(t2)
        self.alerts_label = muted()
        ah.addWidget(self.alerts_label)
        ah.addStretch()
        clear = QPushButton("Limpar")
        clear.clicked.connect(self.clear_alerts)
        ah.addWidget(clear)
        bl.addLayout(ah)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["", "Hora", "Busca", "Item", "Preço", "Vendedor"])
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(3, QHeaderView.Stretch)
        hh.setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 86)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.cellDoubleClicked.connect(self._alert_clicked)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._alert_menu)
        bl.addWidget(self.table)

        vsplit = QSplitter(Qt.Vertical)
        vsplit.addWidget(hsplit)
        vsplit.addWidget(bottom)
        vsplit.setSizes([580, 280])

        root = QWidget()
        rl = QVBoxLayout(root)
        rl.setContentsMargins(12, 10, 12, 6)
        rl.setSpacing(8)
        rl.addLayout(top)
        rl.addLayout(opts)
        rl.addWidget(vsplit)
        self.setCentralWidget(root)
        self.resize(1480, 940)
        self._update_alerts_label()
        if self.on_top.isChecked():
            self._set_on_top(True)

    def _set_cfg(self, key, value):
        self.cfg[key] = value
        save_config(self.cfg)

    # ================================================================ cotacao
    def _table(self):
        """{moeda: valor em divines}. poe.ninja (todas as moedas) + seus valores de ex/chaos."""
        t = dict(self.cfg.get("rate_table") or {})
        t["divine"] = t["divine orb"] = 1.0
        ex, ch = to_float(self.cfg.get("rate_ex")), to_float(self.cfg.get("rate_chaos"))
        if ex:
            t["exalted"] = t["exalted orb"] = 1 / ex
        if ch:
            t["chaos"] = t["chaos orb"] = 1 / ch
        return t

    def _save_rates(self):
        self.cfg["rate_ex"] = self.rate_ex.text().strip()
        self.cfg["rate_chaos"] = self.rate_chaos.text().strip()
        save_config(self.cfg)

    def _toggle_ninja(self, on):
        self._set_cfg("ninja_auto", on)
        for w in (self.rate_ex, self.rate_chaos):
            w.setReadOnly(on)
            w.style().unpolish(w)
            w.style().polish(w)
        self.ninja_btn.setEnabled(on)
        if on:
            self.ninja_timer.start(NINJA_EVERY_MS)
            self.refresh_ninja()
        else:
            self.ninja_timer.stop()
            self.ninja_label.setText("manual")
            self.ninja_label.setToolTip("")

    def refresh_ninja(self):
        if not self.ninja_auto.isChecked() or (self.ninja_worker and self.ninja_worker.isRunning()):
            return
        self.ninja_label.setText("atualizando…")
        self.ninja_worker = NinjaWorker(self.cfg["league"])
        self.ninja_worker.done.connect(self._ninja_done)
        self.ninja_worker.start()

    def _ninja_done(self, res):
        if not self.ninja_auto.isChecked():
            return
        if isinstance(res, Exception):
            self.ninja_label.setText("falhou — usando a última")
            self.ninja_label.setToolTip(str(res))
            return
        league, table = res
        self.cfg["rate_table"] = table
        ex = currency_value(table, "exalted orb")
        ch = currency_value(table, "chaos orb")
        if ex:
            self.rate_ex.setText("%g" % round(1 / ex, 2))
        if ch:
            self.rate_chaos.setText("%g" % round(1 / ch, 2))
        self._save_rates()
        n = len({k for k in table if " " not in k})
        self.ninja_label.setText(f"atualizado {QDateTime.currentDateTime().toString('HH:mm')}")
        self.ninja_label.setToolTip(f"poe.ninja — liga {league} — {n} moedas com cotação")

    # ================================================================ buscas
    def _label(self, s, status=""):
        value, cur = search_max(s)
        mx = f"   ·   até {fmt_max(value)} {CUR_SHORT.get(cur, cur)}" if value else ""
        return f"{s['name']}{mx}\n{status}" if status else f"{s['name']}{mx}"

    def _add_list_item(self, s):
        it = QListWidgetItem(self._label(s))
        it.setData(Qt.UserRole, s["id"])
        it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
        self.list.blockSignals(True)
        it.setCheckState(Qt.Checked if s.get("enabled", True) else Qt.Unchecked)
        self.list.addItem(it)
        self.list.blockSignals(False)
        return it

    def _find_item(self, sid):
        for i in range(self.list.count()):
            it = self.list.item(i)
            if it.data(Qt.UserRole) == sid:
                return it
        return None

    def _set_item_text(self, sid, text, color="#55524b"):
        it = self._find_item(sid)
        if it:
            self.list.blockSignals(True)
            it.setText(text)
            it.setIcon(dot_icon(color))
            self.list.blockSignals(False)

    def _search(self, sid):
        return next((s for s in self.cfg["searches"] if s["id"] == sid), None)

    def _open_view(self, s):
        if s["id"] in self.views:
            return
        v = SearchView(s, self.profile, self)
        self.views[s["id"]] = v
        self.tabs.addTab(v, s["name"])
        self._start_later(v)
        self.update_status(v)

    def _close_view(self, sid):
        v = self.views.pop(sid, None)
        if v:
            self.tabs.removeTab(self.tabs.indexOf(v))
            v.shutdown()
        s = self._search(sid)
        if s:
            self._set_item_text(sid, self._label(s, "Desativada"))

    def add_search(self):
        d = SearchDialog(self)
        if d.exec() != QDialog.Accepted:
            return
        league, sid = parse_search(d.link.text())
        if not sid:
            QMessageBox.warning(self, APP_NAME, "Não reconheci o link. Cole o endereço da busca do trade2.")
            return
        if self._search(sid):
            QMessageBox.information(self, APP_NAME, "Essa busca já está na lista.")
            return
        if league and league != self.cfg["league"]:
            r = QMessageBox.question(
                self, APP_NAME,
                f"O link é da liga “{league}”, e o app está em “{self.cfg['league']}”.\n"
                f"Trocar o app para “{league}”?")
            if r == QMessageBox.Yes:
                self.league.setText(league)
                self.apply_league()
        s = {"id": sid, "url": d.link.text().strip(), "name": d.name.text().strip() or sid[:20],
             "sound": d.sound.currentText(), "enabled": True, **d.max_fields()}
        self.cfg["searches"].append(s)
        save_config(self.cfg)
        self._add_list_item(s)
        self._open_view(s)

    def _edit_search(self, sid):
        s = self._search(sid)
        if not s:
            return
        d = SearchDialog(self, s)
        if d.exec() != QDialog.Accepted:
            return
        s["name"] = d.name.text().strip() or s["name"]
        s.update(d.max_fields())
        s["sound"] = d.sound.currentText()
        save_config(self.cfg)
        v = self.views.get(sid)
        if v:
            self.tabs.setTabText(self.tabs.indexOf(v), s["name"])
            self.update_status(v)
        else:
            self._set_item_text(sid, self._label(s, "Desativada"))

    def remove_search(self, sid):
        s = self._search(sid)
        if s and QMessageBox.question(self, APP_NAME, f"Remover a busca “{s['name']}”?") != QMessageBox.Yes:
            return
        self._close_view(sid)
        self.cfg["searches"] = [x for x in self.cfg["searches"] if x["id"] != sid]
        save_config(self.cfg)
        it = self._find_item(sid)
        if it:
            self.list.takeItem(self.list.row(it))
        if self.last_alert and self.last_alert[0] == sid:
            self.last_alert = None
            self._update_go_btn()

    def _item_toggled(self, it):
        sid = it.data(Qt.UserRole)
        s = self._search(sid)
        if not s:
            return
        s["enabled"] = it.checkState() == Qt.Checked
        save_config(self.cfg)
        if s["enabled"]:
            self._open_view(s)
        else:
            self._close_view(sid)

    def _item_clicked(self, it):
        v = self.views.get(it.data(Qt.UserRole))
        if v:
            self.tabs.setCurrentWidget(v)

    def _list_menu(self, pos):
        it = self.list.itemAt(pos)
        if not it:
            return
        sid = it.data(Qt.UserRole)
        m = QMenu(self)
        actions = {
            "Editar (nome, máximo, som)": lambda: self._edit_search(sid),
            "Abrir no navegador": lambda: self.open_in_browser(sid),
            "Copiar link": lambda: self.copy_link(sid),
            "Recarregar": lambda: sid in self.views and self.views[sid].start(self.cfg["league"]),
            "Remover": lambda: self.remove_search(sid),
        }
        for text, fn in actions.items():
            a = QAction(text, m)
            a.triggered.connect(fn)
            m.addAction(a)
        m.exec(self.list.mapToGlobal(pos))

    def apply_league(self):
        league = self.league.text().strip()
        if not league:
            return
        self.cfg["league"] = league
        save_config(self.cfg)
        self.reload_all()
        self.refresh_ninja()

    def reload_all(self):
        for v in self.views.values():
            self._start_later(v)
        
    def _start_later(self, v):
        """Abre as buscas uma de cada vez (1,5 s entre elas) para nao estourar o limite do site."""
        now = time.time()
        self._next_start = max(getattr(self, "_next_start", 0.0), now)
        delay = int((self._next_start - now) * 1000)
        self._next_start += 1.5
        QTimer.singleShot(delay, lambda: v.closed or v.start(self.cfg["league"]))        

    def _watchdog(self):
        now = time.time()
        for v in self.views.values():
            if now - v.last_seen > STALE_SECONDS:
                v.start(self.cfg["league"])

    # ================================================================ alertas
    def update_status(self, v):
        st = v.status
        if not st:
            label, color = "Carregando", "#8a857b"
        elif st.get("loggedOut"):
            label, color = "Faça login", "#d0503c"
        elif st.get("live") == "on" and st.get("armed"):
            label, color = "Ao vivo", "#5bb974"
        elif st.get("live") == "off":
            label, color = "Live caiu — religando", "#e08a3a"
        elif not st.get("armed"):
            label, color = "Conectando", "#d8b44a"
        else:
            label, color = "Verificando", "#d8b44a"
        n = st.get("alerts", 0) if st else 0
        if n:
            label += f"   ·   {n} novo(s)"
        table = self._table()
        ref = reference_div(st.get("prices") if st else None, table)
        if ref:
            _v, cur = search_max(v.search)
            unit = currency_value(table, cur) if cur and cur != "Divine" else None
            shown, short = (ref / unit, CUR_SHORT[cur]) if unit else (ref, "div")
            num = f"{shown:.0f}" if shown >= 10 else f"{shown:.2f}".rstrip("0").rstrip(".")
            label += f"   ·   ref. ~{num} {short}"
        self._set_item_text(v.search["id"], self._label(v.search, label), color)

    def on_alert(self, v, msg):
        sid = v.search["id"]
        real = sid != "_teste"
        if real and self.views.get(sid) is not v:
            return  # busca removida/desativada: nunca avisa
        price = msg.get("price", "")
        table = self._table()
        div = price_in_div(price, table, msg.get("cur", ""))
        mx = max_in_div(v.search, table)
        if mx and div is not None and div > mx:
            self.filtered += 1
            self._update_alerts_label()
            return
        deal_pct = self.deal.value()
        deal = bool(mx and div is not None and deal_pct and div <= mx * deal_pct / 100)
        _, cur = search_max(v.search)
        unit = currency_value(table, cur) if cur and cur != "Divine" else None
        if div is not None and unit and cur.lower()[:5] not in price.lower():
            price += f"  (≈ {div / unit:.1f} {CUR_SHORT[cur]})"  # na moeda do seu maximo
        elif div is not None and "divine" not in price.lower():
            price += f"  (≈ {div:.2f} div)"
        elif div is None and price and mx:
            price += "  (?)"

        now = QDateTime.currentDateTime()
        name = ("★  " if deal else "") + msg.get("name", "")
        self._log_history(now, v.search["name"], msg.get("name", ""), price, div,
                          msg.get("seller", ""), deal)

        key = (sid, msg.get("id"), msg.get("account", ""), msg.get("accountUrl", ""))
        vals = [now.toString("HH:mm:ss"), v.search["name"], name, price, msg.get("seller", "")]
        self.table.insertRow(0)
        btn = QPushButton("Abrir")
        btn.setObjectName("primary" if deal else "")
        btn.setToolTip("Abre no seu navegador só o anúncio deste vendedor")
        btn.clicked.connect(lambda _=False, k=key: self.open_alert(k))
        self.table.setCellWidget(0, 0, btn)
        bold = QFont()
        bold.setBold(True)
        for col, val in enumerate(vals, start=1):
            cell = QTableWidgetItem(val)
            cell.setData(Qt.UserRole, key)
            if deal:
                cell.setBackground(QBrush(QColor("#4a3714")))
                cell.setForeground(QBrush(QColor("#ffd27a")))
                cell.setFont(bold)
            elif self.paused:
                cell.setForeground(QBrush(QColor("#8a857b")))
            self.table.setItem(0, col, cell)
        if self.table.rowCount() > 500:
            self.table.removeRow(self.table.rowCount() - 1)
        self.table.resizeColumnToContents(1)
        if real:
            self.last_alert = key
        self._update_go_btn(msg)

        if self.paused:
            return
        title = ("Ofertão — " if deal else "") + v.search["name"]
        self.tray.showMessage(title, f"{msg.get('name', '')}\n{price}\n(clique para abrir no navegador)",
                              QSystemTrayIcon.Information, 6000)
        if self.sound.isChecked():
            play_sound(DEAL_SOUND if deal else SOUNDS.get(v.search.get("sound", "Padrão"), SOUNDS["Padrão"]))
        QApplication.alert(self)
        if real and self.auto_open.isChecked():
            self.open_alert(key)

    def _log_history(self, when, search, item, price, div, seller, deal):
        try:
            new = not os.path.exists(HISTORY_PATH)
            with open(HISTORY_PATH, "a", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                if new:
                    w.writerow(["data", "hora", "busca", "item", "preco", "divines", "vendedor",
                                "liga", "ofertao"])
                w.writerow([when.toString("yyyy-MM-dd"), when.toString("HH:mm:ss"), search, item,
                            price, f"{div:.3f}".replace(".", ",") if div is not None else "",
                            seller, self.cfg["league"], "sim" if deal else ""])
        except OSError:
            pass

    def open_history(self):
        if not os.path.exists(HISTORY_PATH):
            QMessageBox.information(self, APP_NAME, "Ainda não há alertas no histórico.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(HISTORY_PATH))

    def _update_alerts_label(self):
        extra = f"   ·   {self.filtered} ignorado(s) por estar acima do máximo" if self.filtered else ""
        self.alerts_label.setText("duplo clique mostra o item aqui no app" + extra)

    def clear_alerts(self):
        self.table.setRowCount(0)
        self.filtered = 0
        self._update_alerts_label()

    def toggle_pause(self):
        self.paused = not self.paused
        self.pause_btn.setText("Retomar avisos" if self.paused else "Pausar avisos")
        self.pause_btn.setObjectName("paused" if self.paused else "")
        self.pause_btn.style().unpolish(self.pause_btn)
        self.pause_btn.style().polish(self.pause_btn)
        self.setWindowTitle(APP_NAME + ("  —  AVISOS PAUSADOS" if self.paused else ""))

    # ================================================================ navegador
    def _update_go_btn(self, msg=None):
        hk = self.cfg.get("hotkey", "F9")
        if msg and self.last_alert:
            self.go_btn.setText(f"Abrir: {msg.get('name', '')[:24]}   ·   {hk}")
        else:
            self.go_btn.setText(f"Abrir último alerta   ·   {hk}")

    def _url_for(self, sid):
        s = self._search(sid)
        return search_url(self.cfg["league"], s) if s else None

    def copy_link(self, sid):
        url = self._url_for(sid)
        if url:
            QApplication.clipboard().setText(url)
            self.statusBar().showMessage("Link copiado.", 4000)

    def open_alert(self, key=None):
        """Abre o anuncio do alerta: a busca filtrada pela conta do vendedor."""
        key = key or self.last_alert
        if not key:
            self.statusBar().showMessage("Nenhum alerta ainda.", 4000)
            return
        sid, _item, account, _url = key
        url = seller_search_url(self._url_for(sid), account)
        if not url:
            self.open_in_browser(sid)  # link antigo ou sem vendedor: abre a busca inteira
            return
        QApplication.clipboard().setText(account)
        QDesktopServices.openUrl(QUrl.fromEncoded(url.encode()))
        self.statusBar().showMessage(f"Abrindo o anúncio de {account} (nome do vendedor copiado).", 6000)

    def open_in_browser(self, sid=None):
        if sid is None:
            if not self.last_alert:
                self.statusBar().showMessage("Nenhum alerta ainda.", 4000)
                return
            sid = self.last_alert[0]
        url = self._url_for(sid)
        if not url:
            self.statusBar().showMessage("Essa busca não existe mais.", 4000)
            return
        QApplication.clipboard().setText(url)
        QDesktopServices.openUrl(QUrl.fromEncoded(url.encode()))
        self.statusBar().showMessage("Abrindo no seu navegador (link também copiado).", 5000)

    def _start_hotkey(self, name):
        if self.hotkey:
            self.hotkey.stop()
        self.hotkey = GlobalHotkey(name)
        self.hotkey.pressed.connect(lambda: self.open_alert())
        self.hotkey.start()

        def check():
            if sys.platform.startswith("win") and not self.hotkey.ok:
                self.statusBar().showMessage(
                    f"Não consegui registrar {name}: outro programa já usa essa tecla.", 8000)
        QTimer.singleShot(500, check)
        self._update_go_btn()

    def _change_hotkey(self, name):
        self._set_cfg("hotkey", name)
        self._start_hotkey(name)

    def _set_on_top(self, on):
        self._set_cfg("on_top", on)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
        self.show()

    def _alert_clicked(self, row, _col):
        cell = self.table.item(row, 1)
        if not cell:
            return
        sid, item_id = cell.data(Qt.UserRole)[:2]
        v = self.views.get(sid)
        if not v:
            return
        self.tabs.setCurrentWidget(v)
        v.page().runJavaScript(f"window.__tm2 && window.__tm2.focus({json.dumps(item_id)})")

    def _alert_menu(self, pos):
        row = self.table.rowAt(pos.y())
        cell = self.table.item(row, 1) if row >= 0 else None
        if not cell:
            return
        key = tuple(cell.data(Qt.UserRole))
        _sid, _item, account, profile = key
        m = QMenu(self)
        m.addAction("Abrir anúncio no navegador").triggered.connect(lambda: self.open_alert(key))
        a = m.addAction("Abrir perfil do vendedor")
        a.setEnabled(bool(profile))
        a.triggered.connect(lambda: QDesktopServices.openUrl(QUrl(profile)))
        a = m.addAction("Copiar nome do vendedor")
        a.setEnabled(bool(account))
        a.triggered.connect(lambda: QApplication.clipboard().setText(account))
        m.addAction("Mostrar no app").triggered.connect(lambda: self._alert_clicked(row, 1))
        m.exec(self.table.viewport().mapToGlobal(pos))

    def test_alert(self):
        class Fake:
            search = {"id": "_teste", "name": "Teste", "max_value": 10, "max_cur": "Divine"}
        self.on_alert(Fake(), {"name": "Item de teste", "price": "4 × Divine Orb", "seller": "-"})

    # ================================================================ conta / diag
    def open_login(self):
        LoginWindow(self.profile, self).exec()
        self.reload_all()

    def diagnostics(self):
        v = self.tabs.currentWidget()
        if not isinstance(v, SearchView):
            QMessageBox.information(self, APP_NAME, "Abra uma aba de busca primeiro.")
            return

        def show(result):
            text = result or "Script não carregou nesta página (window.__tm2 ausente)."
            path = os.path.join(DATA_DIR, "diagnostico.txt")
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
            except OSError:
                path = "(não foi possível salvar)"
            d = QDialog(self)
            d.setWindowTitle("Diagnóstico")
            lay = QVBoxLayout(d)
            lay.addWidget(QLabel(f"Salvo em: {path}"))
            box = QPlainTextEdit(text)
            box.setReadOnly(True)
            lay.addWidget(box)
            d.resize(900, 650)
            d.exec()

        v.page().runJavaScript("window.__tm2 ? window.__tm2.diag() : null", 0, show)

    def closeEvent(self, e):
        if self.hotkey:
            self.hotkey.stop()
        for v in list(self.views.values()):
            v.closed = True
            v.page().deleteLater()
        super().closeEvent(e)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    dark = DarkTitleBars(app)
    app.installEventFilter(dark)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()