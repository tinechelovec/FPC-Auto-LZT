from __future__ import annotations

import html
import json
import logging
import os
import queue
import re
import shutil
import threading
import time
import uuid
import zipfile
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

import requests

try:
    from bs4 import BeautifulSoup
except Exception:
    BeautifulSoup = None

try:
    from FunPayAPI import types as fp_types
except Exception:
    fp_types = None

try:
    from tg_bot import CBT as _CBT
except Exception:
    _CBT = None

try:
    from telebot import types as tg_types
except Exception:
    tg_types = None

NAME = 'Auto LZT'
VERSION = '1.0.0'
DESCRIPTION = 'Автоматическая продажа аккаунтов с LZT Market.'
CREDITS = '@tinechelovec'
UUID = 'c8f24d19-7a63-4e05-b312-9d5a6f2e8c41'

_CBT_PLUGIN_SETTINGS = getattr(_CBT, 'PLUGIN_SETTINGS', None) if _CBT else None
CBT_SETTINGS = f'{_CBT_PLUGIN_SETTINGS}:{UUID}:0' if _CBT_PLUGIN_SETTINGS is not None else ''
SETTINGS_PAGE = False

LZT_SITE_URL = 'https://lzt.market/account/api'
LZT_MARKET_URL = 'https://lzt.market'
LZT_DOCS_URL = 'https://lzt-market.readme.io/reference/information'
LZT_DEFAULT_BASE_URL = 'https://prod-api.lzt.market'

CREATOR_URL = 'https://t.me/tinechelovec'
CHANNEL_URL = 'https://t.me/by_thc'
GROUP_URL = 'https://t.me/dev_thc_chat'
INSTRUCTION_URL = 'https://teletype.in/@tinechelovec/Auto-LZT'
GITHUB_URL = 'https://github.com/tinechelovec/FPC-Auto-LZT'
GITHUB_UPDATE_URL = os.getenv(
    'LZT_PLUGIN_UPDATE_URL',
    'https://raw.githubusercontent.com/tinechelovec/FPC-Auto-LZT/main/Auto-LZT.py',
).strip()

CB_PLUGINS_LIST_OPEN = f"{getattr(_CBT, 'PLUGINS_LIST', '44')}:0" if _CBT else '44:0'

logger = logging.getLogger('FPC.Auto-LZT')
LP = '[Auto-LZT]'

BASE_DIR = os.getcwd()
STORAGE_DIR = os.path.join('storage', 'plugins', 'auto_lzt')
DATABASES_DIR = os.path.join(STORAGE_DIR, 'databases')
LOG_DIR = os.path.join(STORAGE_DIR, 'logs')
BACKUPS_DIR = os.path.join(STORAGE_DIR, 'backups')

CONFIG_FILE = os.path.join(STORAGE_DIR, 'settings.json')
BINDINGS_FILE = os.path.join(STORAGE_DIR, 'bindings.json')
PENDING_FILE = os.path.join(STORAGE_DIR, 'pending_orders.json')
PROCESSED_FILE = os.path.join(STORAGE_DIR, 'processed_orders.json')
ORDER_LOG_FILE = os.path.join(STORAGE_DIR, 'order_log.json')
STATS_FILE = os.path.join(STORAGE_DIR, 'stats.json')
AUTO_DISABLED_FILE = os.path.join(STORAGE_DIR, 'auto_disabled_lots.json')
DATABASES_META_FILE = os.path.join(STORAGE_DIR, 'databases.json')
PURCHASED_FILE = os.path.join(STORAGE_DIR, 'purchased_items.json')
COOLDOWN_FILE = os.path.join(STORAGE_DIR, 'funpay_cooldown.json')
LOG_FILE = os.path.join(LOG_DIR, 'plugin.log')

SERVICE_TYPES: Dict[str, Dict[str, Any]] = {
    'search_url': {
        'label': 'По ссылке поиска LZT',
        'icon': '🔗',
        'has_stock': True,
    },
    'category': {
        'label': 'Категория LZT Market',
        'icon': '🎯',
        'has_stock': True,
    },
    'item_id': {
        'label': 'Конкретный товар LZT',
        'icon': '🆔',
        'has_stock': True,
    },
    'database': {
        'label': 'База аккаунтов',
        'icon': '🗃',
        'has_stock': True,
    },
}

LZT_CATEGORIES: List[Tuple[str, str, int]] = [
    ('steam', 'Steam', 1),
    ('epicgames', 'Epic Games', 9),
    ('riot', 'Riot (Valorant / LoL)', 13),
    ('minecraft', 'Minecraft', 28),
    ('supercell', 'Supercell', 15),
    ('ea', 'EA (Origin)', 3),
    ('uplay', 'Ubisoft (Uplay)', 5),
    ('fortnite', 'Fortnite', 9),
    ('battlenet', 'Battle.net', 11),
    ('socialclub', 'Social Club (GTA)', 7),
    ('wot', 'World of Tanks', 14),
    ('wot-blitz', 'WoT Blitz', 16),
    ('discord', 'Discord', 22),
    ('vkontakte', 'VK', 2),
    ('tiktok', 'TikTok', 20),
    ('instagram', 'Instagram', 10),
    ('chatgpt', 'ChatGPT', 30),
]

LZT_CATEGORY_MAP: Dict[str, Tuple[str, int]] = {slug: (title, cid) for slug, title, cid in LZT_CATEGORIES}

LZT_ORIGINS: Dict[str, str] = {
    'any': 'Любое происхождение',
    'autoreg': 'Авторег',
    'personal': 'Личный',
    'resale': 'Перепродажа',
    'brute': 'Брут',
    'stealer': 'Стилер',
    'phishing': 'Фишинг',
    'self_registration': 'Саморег',
}

DEFAULT_BUYER_MESSAGES: Dict[str, str] = {
    'payment_received': (
        '➖➖➖➖➖➖➖➖\n'
        '✅ Оплата по заказу #{order_id} получена! Подбираю и проверяю аккаунт, обычно это занимает меньше минуты...\n'
        '➖➖➖➖➖➖➖➖'
    ),
    'goods_header': (
        '✅ Ваш товар по заказу #{order_id} ({product_title}):\n'
        'ℹ️ Для получения кодов, почтового сервиса и отвязки Steam Guard напишите: !инфо_{order_id}'
    ),
    'goods_footer': (
        '🙏 Проверьте товар и подтвердите заказ:\n'
        '{order_url}\n'
        '⭐ Будем рады отзыву!\n'
        '➖➖➖➖➖➖➖➖'
    ),
    'refund': (
        '➖➖➖➖➖➖➖➖\n'
        '😔 К сожалению, выдать товар по заказу #{order_id} не получилось.\n'
        '💸 Деньги возвращены. Приносим извинения!\n'
        '➖➖➖➖➖➖➖➖'
    ),
    'delay': (
        '➖➖➖➖➖➖➖➖\n'
        '⏳ Возникла задержка с выдачей заказа #{order_id}.\n'
        'Продавец уже уведомлён и решит вопрос в ближайшее время.\n'
        '➖➖➖➖➖➖➖➖'
    ),
}

BUYER_MESSAGE_LABELS: Dict[str, str] = {
    'payment_received': 'Оплата получена',
    'goods_header': 'Заголовок выдачи',
    'goods_footer': 'После выдачи',
    'refund': 'Возврат денег',
    'delay': 'Задержка / ручная проверка',
}

DEFAULT_CONFIG: Dict[str, Any] = {
    'api_token': '',
    'base_url': LZT_DEFAULT_BASE_URL,
    'proxy': '',
    'balance_id': '',
    'plugin_enabled': True,
    'buyer_stock_command_enabled': True,
    'buyer_code_commands_enabled': True,
    'auto_refund_enabled': False,
    'sold_item_action': 'wait_seller',
    'low_balance_threshold_rub': 200.0,
    'balance_check_interval_min': 10,
    'notifications_enabled': True,
    'notify_new_order': True,
    'notify_success': True,
    'notify_failure': True,
    'notify_errors': True,
    'notify_low_balance': True,
    'notify_out_of_stock': True,
    'buyer_messages': dict(DEFAULT_BUYER_MESSAGES),
    'lot_buyer_messages': {},
    'auto_lots_by_stock': True,
    'auto_lots_by_balance': True,
    'auto_reenable_api_lots': True,
    'fp_auto_sync_sec': 90,
    'max_order_qty': 20,
    'loss_protection': True,
    'loss_min_margin_percent': 0.0,
    'match_by_title': True,
    'lot_cache': [],
    'ignored_lot_ids': [],
}

DEFAULT_STATS: Dict[str, Any] = {
    'total_orders': 0,
    'total_failed': 0,
    'total_qty': 0,
    'total_revenue_rub': 0.0,
    'total_cost_rub': 0.0,
    'items': {},
    'last_order_at': '',
}

_STORAGE_TYPES: Dict[str, type] = {
    'settings.json': dict,
    'bindings.json': dict,
    'pending_orders.json': dict,
    'processed_orders.json': dict,
    'order_log.json': list,
    'stats.json': dict,
    'auto_disabled_lots.json': dict,
    'databases.json': dict,
    'purchased_items.json': dict,
}

cardinal = None
bot = None
admin_chat_id: Optional[int] = None
lzt_client: Optional['LZTClient'] = None

_config: Dict[str, Any] = {}
_bindings: Dict[str, Dict[str, Any]] = {}
_pending: Dict[str, Dict[str, Any]] = {}
_processed: Dict[str, float] = {}
_seen: set = set()
_auto_disabled: Dict[str, Any] = {}
_purchased: Dict[str, Dict[str, Any]] = {}

_config_lock = threading.RLock()
_bindings_lock = threading.RLock()
_orders_lock = threading.RLock()
_purchased_lock = threading.RLock()
_database_lock = threading.RLock()
_stats_lock = threading.RLock()
_maintenance_lock = threading.RLock()

_stop_event = globals().get('_stop_event') or threading.Event()
_runtime_lock = globals().get('_runtime_lock') or threading.RLock()
_runtime_generation = int(globals().get('_runtime_generation', 0) or 0)
_telegram_handlers_target = globals().get('_telegram_handlers_target', None)
_stock_sync_lock = globals().get('_stock_sync_lock') or threading.RLock()
_stock_sync_state: Dict[str, Any] = {}

_waiting: Dict[int, Dict[str, Any]] = {}
_active_workers: set = set()

_last_profile: Dict[str, Any] = {
    'ts': 0.0,
    'user_id': 0,
    'username': '',
    'balance': None,
    'main_balance': None,
    'balances': [],
    'hold': None,
    'currency': 'rub',
}
_low_balance_alerted = False
_oos_alerted: set = set()
_search_stock_cache: Dict[str, Dict[str, Any]] = {}
_categories_cache: Dict[str, Any] = {'ts': 0.0, 'items': []}

_lot_request_lock = threading.RLock()
_lot_retry_at = 0.0
_lot_next_at = 0.0
_stock_wake = threading.Event()
_event_queues: Dict[str, queue.Queue] = {}
_event_keys: set = set()
_event_lock = threading.Lock()
_last_lot_discovery_ts = 0.0
_last_lot_discovery_report: Dict[str, Any] = {'found': 0, 'errors': 0}

MSG_SEP = '➖➖➖➖➖➖➖➖'
BUYER_MSG_LIMIT = 900
BUYER_MSG_MAX_LINES = 15
PROCESSED_MAX_ITEMS = 5000
PROCESSED_RETENTION_SEC = 30 * 24 * 60 * 60
PAGE_SIZE = 8

TAG_RE = re.compile(r'\blzt:(\d+)(?::[A-Za-z0-9_.-]+)?\b')
ORDER_PAID_RE = re.compile(r'оплатил(?:а)? заказ\s*#([A-Za-z0-9]+)')
STOCK_COMMAND_RE = re.compile(r'^[!/](?:сток|stock)(?:_|\s+)([0-9]{1,18})$', re.IGNORECASE)
STOCK_COMMAND_HELP_RE = re.compile(r'^[!/](?:сток|stock)_?$', re.IGNORECASE)
INFO_COMMAND_RE = re.compile(r'^[!/](?:инфо|info|помощь|help|команды)(?:[_\s]+(\S+))?$', re.IGNORECASE)
CODE_COMMAND_RE = re.compile(r'^[!/](?:код|code|guard|гуард|steamguard)(?:[_\s]+(\S+))?$', re.IGNORECASE)
MAIL_COMMAND_RE = re.compile(r'^[!/](?:почта|mail|email|письмо)(?:[_\s]+(\S+))?$', re.IGNORECASE)
UNSDA_COMMAND_RE = re.compile(r'^[!/](?:сда|sda|unsda|отвязать|отвязка)(?:[_\s]+(\S+))?$', re.IGNORECASE)
INVISIBLE_RE = re.compile(r'[\u2061\u200b\u200c\u200d\ufeff]')
GOODS_INVISIBLE_RE = re.compile(r'[\u00ad\u034f\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]')

_cmd_dedup_lock = threading.Lock()
_cmd_dedup_seen: Dict[str, float] = {}


def _ensure_storage_layout() -> List[str]:
    errors = []
    for raw in (STORAGE_DIR, DATABASES_DIR, LOG_DIR, BACKUPS_DIR):
        try:
            Path(raw).mkdir(parents=True, exist_ok=True)
        except Exception as e:
            errors.append(f'{raw}: {e}')
    return errors


def _raw_json(path: Path, expected=None):
    try:
        with path.open('r', encoding='utf-8') as f:
            value = json.load(f)
        if expected is not None and not isinstance(value, expected):
            return None
        return value
    except Exception:
        return None


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    with tmp.open('w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    with tmp.open('r', encoding='utf-8') as f:
        json.load(f)
    os.replace(tmp, path)


def load_json(path: str, default: Any) -> Any:
    primary = Path(path)
    backup = Path(path + '.bak')
    primary_error = None
    if primary.exists():
        try:
            with primary.open('r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            primary_error = e
            logger.warning(f'{LP} load_json {primary.name}: {e}')
    if backup.exists():
        try:
            with backup.open('r', encoding='utf-8') as f:
                restored = json.load(f)
            if primary.exists() and primary_error is not None:
                stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
                corrupt = primary.with_name(primary.name + f'.corrupt.{stamp}')
                try:
                    os.replace(primary, corrupt)
                except Exception:
                    pass
            try:
                _atomic_write_json(primary, restored)
                logger.warning(f'{LP} {primary.name} restored from backup')
            except Exception as e:
                logger.warning(f'{LP} cannot restore {primary.name} from backup: {e}')
            return restored
        except Exception as e:
            logger.warning(f'{LP} load_json {backup.name}: {e}')
    return default


def save_json(path: str, data: Any) -> None:
    primary = Path(path)
    backup = Path(path + '.bak')
    try:
        if primary.exists():
            try:
                with primary.open('r', encoding='utf-8') as f:
                    json.load(f)
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(primary, backup)
            except Exception:
                pass
        _atomic_write_json(primary, data)
    except Exception as e:
        logger.error(f'{LP} save_json {primary.name}: {e}')


def _log_event(event: str, level: int = logging.INFO, **fields: Any) -> None:
    parts = [f'event={str(event or "event").replace(chr(10), " ")[:80]}']
    for key, value in fields.items():
        if value is None:
            continue
        name = str(key or 'field')[:60]
        if any(tok in name.lower() for tok in ('api_key', 'secret', 'token', 'password', 'accounts', 'guard_code', 'auth_code', 'confirm_code', 'email_code', 'credentials', 'login')):
            text = '***'
        else:
            text = str(value).replace('\r', ' ').replace('\n', ' ')[:240]
        parts.append(f'{name}={text}')
    logger.log(level, f'{LP} ' + ' '.join(parts))


def _close_file_logging(target_path: Optional[str] = None) -> None:
    target = os.path.normcase(str(Path(target_path or LOG_FILE).resolve())) if (target_path or LOG_FILE) else ''
    for handler in list(logger.handlers):
        if not isinstance(handler, logging.FileHandler):
            continue
        current = os.path.normcase(str(Path(getattr(handler, 'baseFilename', '') or '').resolve()))
        if target and current != target:
            continue
        try:
            handler.acquire()
            try:
                if getattr(handler, 'stream', None):
                    handler.flush()
                logger.removeHandler(handler)
                handler.close()
            finally:
                handler.release()
        except Exception:
            try:
                logger.removeHandler(handler)
                handler.close()
            except Exception:
                pass


def _configure_file_logging() -> None:
    try:
        if _ensure_storage_layout():
            return
        target = os.path.normcase(str(Path(LOG_FILE).resolve()))
        for handler in list(logger.handlers):
            if isinstance(handler, logging.FileHandler) and os.path.normcase(str(Path(getattr(handler, 'baseFilename', '') or '').resolve())) == target:
                return
        handler = logging.FileHandler(LOG_FILE, encoding='utf-8')
        handler.setFormatter(logging.Formatter('%(asctime)s [%(levelname)s] %(message)s'))
        logger.addHandler(handler)
    except Exception as e:
        logger.warning(f'{LP} file logging disabled: {e}')


def _now_str() -> str:
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ''))


def _fmt_rub(val: Any) -> str:
    if val is None:
        return '-'
    try:
        return f'{float(val):.2f} ₽'
    except Exception:
        return '-'


def _mask_key(key: Any) -> str:
    s = str(key or '').strip()
    if not s:
        return 'не задан'
    if len(s) <= 8:
        return '*' * len(s)
    return f'{s[:4]}...{s[-4:]}'


def _norm_title(s: str) -> str:
    return re.sub(r'\s+', ' ', INVISIBLE_RE.sub('', s or '')).strip().lower()


def _clean_text(s: str) -> str:
    return INVISIBLE_RE.sub('', s or '').strip()


def _clean_goods_value(s: Any) -> str:
    return GOODS_INVISIBLE_RE.sub('', str(s if s is not None else '')).strip()


def _sanitize_buyer_text(s: Any) -> str:
    txt = str(s if s is not None else '')
    txt = re.sub(r'\bLZT\s*Market\b', '', txt, flags=re.IGNORECASE)
    txt = re.sub(r'\bLZT\s*:\s*', '', txt, flags=re.IGNORECASE)
    txt = re.sub(r'\bLZT\s*#\d+\b', '', txt, flags=re.IGNORECASE)
    txt = re.sub(r'\blzt\.market\b', '', txt, flags=re.IGNORECASE)
    txt = re.sub(r'\bLZT\b', '', txt, flags=re.IGNORECASE)
    txt = re.sub(r'[ \t]{2,}', ' ', txt)
    return txt.strip(' -:')


EMAIL_PROVIDER_INFO: Dict[str, Tuple[str, str]] = {
    'mailwave': ('MailWave', 'https://mailwave.net/mail'),
    'firstmail': ('Firstmail', 'https://firstmail.ltd/webmail/login'),
    'notletters': ('NotLetters', 'https://notletters.com/email-search'),
    'rambler': ('Rambler', 'https://mail.rambler.ru/'),
    'outlook': ('Outlook', 'https://outlook.live.com/'),
    'mail_ru': ('Mail.ru', 'https://e.mail.ru/'),
    'gmail': ('Gmail', 'https://mail.google.com/'),
    'yandex': ('Яндекс Почта', 'https://mail.yandex.ru/'),
    'gmx': ('GMX', 'https://www.gmx.com/'),
    'proton': ('Proton Mail', 'https://mail.proton.me/'),
}


def _detect_email_service(email: str, provider: str = '', login_url: str = '') -> Tuple[str, str]:
    u = str(login_url or '').strip()
    if u.startswith(('http://', 'https://')):
        host = (urlsplit(u).hostname or '').lower()
        if 'mailwave' in host:
            return ('MailWave', u)
        if 'firstmail' in host:
            return ('Firstmail', u)
        if 'notletters' in host:
            return ('NotLetters', u)
        if 'rambler' in host:
            return ('Rambler', u)
        if 'outlook' in host or 'live.com' in host:
            return ('Outlook', u)
        if 'mail.ru' in host:
            return ('Mail.ru', u)
        if 'google' in host or 'gmail' in host:
            return ('Gmail', u)
        if 'yandex' in host:
            return ('Яндекс Почта', u)
        return (host or 'Веб-почта', u)

    p = str(provider or '').strip().lower()
    if p in EMAIL_PROVIDER_INFO:
        return EMAIL_PROVIDER_INFO[p]
    for k, val in EMAIL_PROVIDER_INFO.items():
        if k in p and p:
            return val

    dom = email.split('@', 1)[1].strip().lower() if '@' in str(email or '') else ''
    if not dom:
        return ('Веб-почта / IMAP', '')
    if 'mailwave' in dom:
        return EMAIL_PROVIDER_INFO['mailwave']
    if 'firstmail' in dom:
        return EMAIL_PROVIDER_INFO['firstmail']
    if 'notletters' in dom:
        return EMAIL_PROVIDER_INFO['notletters']
    if dom in ('rambler.ru', 'lenta.ru', 'autorambler.ru', 'myrambler.ru', 'ro.ru', 'rambler.ua'):
        return EMAIL_PROVIDER_INFO['rambler']
    if dom in ('outlook.com', 'hotmail.com', 'live.com', 'msn.com'):
        return EMAIL_PROVIDER_INFO['outlook']
    if dom in ('mail.ru', 'bk.ru', 'inbox.ru', 'list.ru', 'internet.ru'):
        return EMAIL_PROVIDER_INFO['mail_ru']
    if dom in ('gmail.com', 'googlemail.com'):
        return EMAIL_PROVIDER_INFO['gmail']
    if dom in ('yandex.ru', 'yandex.com', 'ya.ru'):
        return EMAIL_PROVIDER_INFO['yandex']
    if 'gmx.' in dom:
        return EMAIL_PROVIDER_INFO['gmx']
    if dom in ('proton.me', 'protonmail.com'):
        return EMAIL_PROVIDER_INFO['proton']
    return (f'Веб-почта / IMAP ({dom})', '')


def _parse_price(raw: Any) -> float:
    if raw is None:
        return 0.0
    if isinstance(raw, (int, float)):
        return float(raw)
    cleaned = re.sub(r'[^\d.,-]', '', str(raw)).replace(',', '.')
    try:
        return float(cleaned)
    except Exception:
        return 0.0


def _normalize_proxy_url(raw: Any) -> str:
    text = str(raw or '').strip()
    if not text:
        return ''
    if '://' in text:
        return text
    parts = text.split(':')
    if len(parts) == 2:
        return f'http://{parts[0]}:{parts[1]}'
    if len(parts) == 4:
        if parts[1].isdigit():
            return f'http://{quote(parts[2], safe="")}:{quote(parts[3], safe="")}@{parts[0]}:{parts[1]}'
        if parts[3].isdigit():
            return f'http://{quote(parts[0], safe="")}:{quote(parts[1], safe="")}@{parts[2]}:{parts[3]}'
    return f'http://{text}'


def _proxy_dict(raw: Any) -> Optional[Dict[str, str]]:
    url = _normalize_proxy_url(raw)
    if not url:
        return None
    return {'http': url, 'https': url}


def _mask_proxy_url(raw: Any) -> str:
    url = _normalize_proxy_url(raw)
    if not url:
        return 'не задан'
    try:
        parsed = urlsplit(url)
        host = parsed.hostname or ''
        port = f':{parsed.port}' if parsed.port else ''
        auth = f'{parsed.username}:***@' if parsed.username else ''
        return f'{parsed.scheme}://{auth}{host}{port}'
    except Exception:
        return re.sub(r':([^@:/]+)@', ':***@', url)


def _parse_lzt_search_url(raw_url: str) -> Tuple[str, List[Tuple[str, str]]]:
    text = str(raw_url or '').strip()
    if not text:
        raise ValueError('Пустая ссылка поиска LZT Market')
    if not text.startswith(('http://', 'https://')):
        if text.startswith('/'):
            text = f'{LZT_MARKET_URL}{text}'
        else:
            text = f'https://{text}'
    parsed = urlsplit(text)
    host = (parsed.hostname or '').lower()
    if host and not any(d in host for d in ('lzt.market', 'lolz.live', 'lolz.guru', 'zelenka.guru')):
        raise ValueError('Ссылка должна вести на lzt.market')
    path = parsed.path.strip('/')
    if path.startswith('market/'):
        path = path[7:].strip('/')
    if path == 'market':
        path = ''
    params = parse_qsl(parsed.query, keep_blank_values=False)
    has_order = any(k == 'order_by' for k, _ in params)
    if not has_order:
        params.append(('order_by', 'price_to_up'))
    api_path = f'/{path}' if path else '/'
    return api_path, params


def _parse_lzt_item_id(raw: str) -> int:
    text = str(raw or '').strip()
    if text.isdigit():
        return int(text)
    m = re.search(r'(?:lzt\.market|lolz\.live|lolz\.guru|zelenka\.guru)/(?:market/)?(\d+)', text, re.IGNORECASE)
    if m:
        return int(m.group(1))
    m2 = re.search(r'\b(\d{6,12})\b', text)
    if m2:
        return int(m2.group(1))
    return 0


def cfg_get(key: str, default: Any = None) -> Any:
    with _config_lock:
        return _config.get(key, DEFAULT_CONFIG.get(key, default))


def cfg_set(key: str, value: Any) -> None:
    with _config_lock:
        _config[key] = value
        save_json(CONFIG_FILE, _config)


def _buyer_messages() -> Dict[str, str]:
    raw = cfg_get('buyer_messages')
    msgs = dict(DEFAULT_BUYER_MESSAGES)
    if isinstance(raw, dict):
        for k, v in raw.items():
            if k in msgs and isinstance(v, str):
                msgs[k] = v
    return msgs


def _all_lot_buyer_messages() -> Dict[str, Dict[str, str]]:
    raw = cfg_get('lot_buyer_messages')
    out: Dict[str, Dict[str, str]] = {}
    if isinstance(raw, dict):
        for lid, mp in raw.items():
            if not str(lid).isdigit() or not isinstance(mp, dict):
                continue
            clean = {str(k): str(v) for k, v in mp.items() if str(k) in DEFAULT_BUYER_MESSAGES and isinstance(v, str) and v.strip()}
            if clean:
                out[str(lid)] = clean
    return out


def _lot_buyer_messages(lot_id: str) -> Dict[str, str]:
    return dict(_all_lot_buyer_messages().get(str(lot_id), {}))


def _set_lot_buyer_message(lot_id: str, key: str, value: Optional[str]) -> None:
    if key not in DEFAULT_BUYER_MESSAGES:
        return
    lid = str(lot_id)
    all_mp = _all_lot_buyer_messages()
    cur = dict(all_mp.get(lid, {}))
    if value is None or not str(value).strip():
        cur.pop(key, None)
    else:
        cur[key] = str(value)
    if cur:
        all_mp[lid] = cur
    else:
        all_mp.pop(lid, None)
    cfg_set('lot_buyer_messages', all_mp)


def _reset_lot_buyer_messages(lot_id: str) -> None:
    lid = str(lot_id)
    all_mp = _all_lot_buyer_messages()
    if lid in all_mp:
        all_mp.pop(lid, None)
        cfg_set('lot_buyer_messages', all_mp)


def _buyer_message(key: str, lot_id: Optional[str] = None, **kwargs: Any) -> str:
    resolved_lot_id = str(lot_id or '').strip()
    if not resolved_lot_id and kwargs.get('order_id'):
        oid = str(kwargs['order_id'])
        with _orders_lock:
            od = _pending.get(oid)
            if isinstance(od, dict) and od.get('lot_id'):
                resolved_lot_id = str(od['lot_id'])
    tpl = ''
    if resolved_lot_id:
        tpl = _lot_buyer_messages(resolved_lot_id).get(key, '')
    if not tpl:
        tpl = _buyer_messages().get(key) or DEFAULT_BUYER_MESSAGES.get(key, '')
    safe_kwargs = {k: str(v if v is not None else '') for k, v in kwargs.items()}
    try:
        return tpl.format(**safe_kwargs)
    except Exception:
        res = tpl
        for k, v in safe_kwargs.items():
            res = res.replace('{' + k + '}', v)
        return res


def _reset_api_runtime() -> None:
    global lzt_client, _low_balance_alerted
    lzt_client = None
    _low_balance_alerted = False
    _last_profile.update({'ts': 0.0, 'user_id': 0, 'username': '', 'balance': None, 'main_balance': None, 'balances': [], 'hold': None})
    _search_stock_cache.clear()
    _categories_cache.update({'ts': 0.0, 'items': []})


def _service_meta(service_type: Any) -> Dict[str, Any]:
    st = str(service_type or 'search_url').lower()
    return SERVICE_TYPES.get(st, SERVICE_TYPES['search_url'])


def _service_icon(service_type: Any) -> str:
    return str(_service_meta(service_type).get('icon') or '📦')


def _service_label(service_type: Any) -> str:
    return str(_service_meta(service_type).get('label') or 'LZT Market')


def _normalize_binding(raw: Any) -> Dict[str, Any]:
    b = dict(raw) if isinstance(raw, dict) else {}
    stype = str(b.get('service_type') or 'search_url').lower()
    if stype not in SERVICE_TYPES:
        stype = 'search_url'
    b['service_type'] = stype
    b['enabled'] = bool(b.get('enabled', True))
    b['lot_name'] = str(b.get('lot_name') or '')
    b['lot_name_en'] = str(b.get('lot_name_en') or '')
    b['lot_desc_norm'] = str(b.get('lot_desc_norm') or '')
    b['product_title'] = str(b.get('product_title') or '')
    try:
        b['qty_per_unit'] = max(1, int(b.get('qty_per_unit', 1) or 1))
    except Exception:
        b['qty_per_unit'] = 1
    try:
        b['max_price'] = max(0.0, float(b.get('max_price') or 0.0))
    except Exception:
        b['max_price'] = 0.0

    asm = str(b.get('after_sale_mode') or 'keep').strip().lower()
    if asm not in ('keep', 'by_count', 'delete_after'):
        asm = 'keep'
    b['after_sale_mode'] = asm
    try:
        b['after_sale_limit'] = max(1, int(b.get('after_sale_limit') or 1))
    except Exception:
        b['after_sale_limit'] = 1
    try:
        b['after_sale_count'] = max(0, int(b.get('after_sale_count') or 0))
    except Exception:
        b['after_sale_count'] = 0

    fam = str(b.get('fp_amount_mode') or 'off').strip().lower()
    if fam not in ('off', 'by_stock', 'fixed'):
        fam = 'off'
    b['fp_amount_mode'] = fam
    try:
        b['fp_amount_value'] = max(1, min(9999, int(b.get('fp_amount_value') or 1)))
    except Exception:
        b['fp_amount_value'] = 1

    if stype == 'search_url':
        b['search_url'] = str(b.get('search_url') or '').strip()
        if not b['product_title']:
            b['product_title'] = 'Аккаунт'
    elif stype == 'category':
        slug = str(b.get('category_slug') or 'steam').strip().lower()
        b['category_slug'] = slug
        b['origin'] = str(b.get('origin') or 'any').strip().lower()
        if b['origin'] not in LZT_ORIGINS:
            b['origin'] = 'any'
        if not b['product_title']:
            b['product_title'] = LZT_CATEGORY_MAP.get(slug, (slug.title(), 0))[0]
    elif stype == 'item_id':
        try:
            b['item_id'] = int(b.get('item_id') or 0)
        except Exception:
            b['item_id'] = 0
        b['qty_per_unit'] = 1
        if not b['product_title']:
            b['product_title'] = 'Аккаунт'
    elif stype == 'database':
        b['database_id'] = str(b.get('database_id') or '').strip()

    try:
        tn = int(b.get('tag_num') or 0)
        if tn > 0:
            b['tag_num'] = tn
    except Exception:
        pass
    return b


def _next_tag_num_locked() -> int:
    used = set()
    for val in _bindings.values():
        if isinstance(val, dict):
            try:
                tn = int(val.get('tag_num') or 0)
                if tn > 0:
                    used.add(tn)
            except Exception:
                pass
    n = 1
    while n in used:
        n += 1
    return n


def _ensure_binding_tag_num(lot_id: str) -> int:
    lot_id = str(lot_id)
    with _bindings_lock:
        b = _bindings.get(lot_id)
        if not isinstance(b, dict):
            return 0
        try:
            tn = int(b.get('tag_num') or 0)
            if tn > 0:
                return tn
        except Exception:
            pass
        tn = _next_tag_num_locked()
        b['tag_num'] = tn
        _save_bindings()
        return tn


def _normalize_bindings(raw: Any) -> Dict[str, Dict[str, Any]]:
    if not isinstance(raw, dict):
        return {}
    out = {str(k): _normalize_binding(v) for k, v in raw.items() if str(k).isdigit()}
    used = {int(v['tag_num']) for v in out.values() if isinstance(v.get('tag_num'), int) and v['tag_num'] > 0}
    nxt = 1
    for v in out.values():
        if not (isinstance(v.get('tag_num'), int) and v['tag_num'] > 0):
            while nxt in used:
                nxt += 1
            v['tag_num'] = nxt
            used.add(nxt)
            nxt += 1
    return out


def _save_bindings() -> None:
    with _bindings_lock:
        save_json(BINDINGS_FILE, _bindings)


def _binding_tag_str(lot_id: str, binding: Optional[Dict[str, Any]] = None) -> str:
    tn = 0
    if isinstance(binding, dict):
        try:
            tn = int(binding.get('tag_num') or 0)
        except Exception:
            tn = 0
    if tn <= 0:
        tn = _ensure_binding_tag_num(str(lot_id))
    return f'lzt:{tn}' if tn > 0 else f'lzt:{lot_id}'


def _prune_processed_locked() -> None:
    now = time.time()
    cutoff = now - PROCESSED_RETENTION_SEC
    for k in [oid for oid, ts in list(_processed.items()) if float(ts or 0) < cutoff]:
        _processed.pop(k, None)
    if len(_processed) > PROCESSED_MAX_ITEMS:
        for k in sorted(_processed, key=lambda x: float(_processed.get(x) or 0))[:len(_processed) - PROCESSED_MAX_ITEMS]:
            _processed.pop(k, None)


def _order_error_hold(od: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(od, dict):
        return False
    return bool(od.get('error_hold') or od.get('step') == 'manual_check')


def _save_orders_state() -> None:
    with _orders_lock:
        save_json(PENDING_FILE, _pending)
        save_json(PROCESSED_FILE, _processed)


def _save_purchased() -> None:
    with _purchased_lock:
        if len(_purchased) > 2000:
            oldest = sorted(_purchased.keys(), key=lambda k: str(_purchased[k].get('created_at') or ''))[:len(_purchased) - 2000]
            for k in oldest:
                _purchased.pop(k, None)
        save_json(PURCHASED_FILE, _purchased)


def _append_order_log(entry: Dict[str, Any]) -> None:
    with _orders_lock:
        log_rows = load_json(ORDER_LOG_FILE, [])
        if not isinstance(log_rows, list):
            log_rows = []
        log_rows.append(entry)
        if len(log_rows) > 500:
            log_rows = log_rows[-500:]
        save_json(ORDER_LOG_FILE, log_rows)


def _load_stats() -> Dict[str, Any]:
    with _stats_lock:
        st = load_json(STATS_FILE, dict(DEFAULT_STATS))
        if not isinstance(st, dict):
            st = dict(DEFAULT_STATS)
        for k, v in DEFAULT_STATS.items():
            st.setdefault(k, dict(v) if isinstance(v, dict) else v)
        return st


def _record_sale(item_key: str, title: str, qty: int, revenue_rub: float, cost_rub: float, service_type: str = 'search_url') -> None:
    with _stats_lock:
        st = _load_stats()
        st['total_orders'] = int(st.get('total_orders', 0)) + 1
        st['total_qty'] = int(st.get('total_qty', 0)) + int(qty)
        st['total_revenue_rub'] = round(float(st.get('total_revenue_rub', 0.0)) + float(revenue_rub or 0.0), 2)
        st['total_cost_rub'] = round(float(st.get('total_cost_rub', 0.0)) + float(cost_rub or 0.0), 2)
        st['last_order_at'] = _now_str()
        items = st.setdefault('items', {})
        row = items.setdefault(str(item_key), {
            'title': title,
            'service_type': service_type,
            'orders': 0,
            'qty': 0,
            'revenue_rub': 0.0,
            'cost_rub': 0.0,
        })
        row['title'] = title or row.get('title', '')
        row['service_type'] = service_type
        row['orders'] = int(row.get('orders', 0)) + 1
        row['qty'] = int(row.get('qty', 0)) + int(qty)
        row['revenue_rub'] = round(float(row.get('revenue_rub', 0.0)) + float(revenue_rub or 0.0), 2)
        row['cost_rub'] = round(float(row.get('cost_rub', 0.0)) + float(cost_rub or 0.0), 2)
        save_json(STATS_FILE, st)


def _record_fail() -> None:
    with _stats_lock:
        st = _load_stats()
        st['total_failed'] = int(st.get('total_failed', 0)) + 1
        save_json(STATS_FILE, st)


def _save_auto_disabled() -> None:
    save_json(AUTO_DISABLED_FILE, _auto_disabled)


def _database_inventory_path(database_id: str) -> Path:
    safe = re.sub(r'[^a-zA-Z0-9_-]', '', str(database_id or ''))
    if not safe:
        raise ValueError('Некорректный ID базы')
    return Path(DATABASES_DIR) / f'{safe}.json'


def _load_databases_meta() -> Dict[str, Any]:
    with _database_lock:
        raw = load_json(DATABASES_META_FILE, {'schema': 1, 'databases': []})
        if not isinstance(raw, dict) or not isinstance(raw.get('databases'), list):
            raw = {'schema': 1, 'databases': []}
        clean = []
        for item in raw['databases']:
            if not isinstance(item, dict) or not str(item.get('id') or '').strip():
                continue
            row = dict(item)
            row['id'] = str(row['id']).strip()
            row['name'] = str(row.get('name') or f"База {row['id']}")[:80]
            row['search_url'] = str(row.get('search_url') or '').strip()
            row['product_title'] = str(row.get('product_title') or 'Ручная база')[:160]
            row['total_added'] = int(row.get('total_added') or 0)
            row['total_sold'] = int(row.get('total_sold') or 0)
            row['created_at'] = str(row.get('created_at') or _now_str())
            row['updated_at'] = str(row.get('updated_at') or row['created_at'])
            clean.append(row)
        normalized = {'schema': 1, 'databases': clean}
        if normalized != raw or not Path(DATABASES_META_FILE).exists():
            save_json(DATABASES_META_FILE, normalized)
        return normalized


def _save_databases_meta(value: Dict[str, Any]) -> None:
    with _database_lock:
        save_json(DATABASES_META_FILE, {'schema': 1, 'databases': list(value.get('databases', []))})


def _database_by_id(database_id: str) -> Optional[Dict[str, Any]]:
    for item in _load_databases_meta()['databases']:
        if str(item.get('id')) == str(database_id):
            return dict(item)
    return None


def _empty_database_inventory() -> Dict[str, Any]:
    return {'available': [], 'reserved': {}, 'history': []}


def _load_database_inventory(database_id: str) -> Dict[str, Any]:
    with _database_lock:
        path = _database_inventory_path(database_id)
        if not path.exists():
            return _empty_database_inventory()
        raw = _raw_json(path, dict)
        if raw is None:
            raw = _raw_json(Path(str(path) + '.bak'), dict)
        if raw is None:
            raise ValueError('Файл базы повреждён')
        available = raw.get('available') if isinstance(raw.get('available'), list) else []
        reserved = raw.get('reserved') if isinstance(raw.get('reserved'), dict) else {}
        history = raw.get('history') if isinstance(raw.get('history'), list) else []
        clean_reserved = {}
        for oid, vals in reserved.items():
            if isinstance(vals, list):
                clean_reserved[str(oid)] = [str(v) for v in vals if str(v)]
        return {
            'available': [str(v) for v in available if str(v)],
            'reserved': clean_reserved,
            'history': [x for x in history[-100:] if isinstance(x, dict)],
        }


def _save_database_inventory(database_id: str, value: Dict[str, Any]) -> None:
    with _database_lock:
        payload = {
            'available': [str(v) for v in value.get('available', []) if str(v)],
            'reserved': {str(k): [str(v) for v in vals if str(v)] for k, vals in (value.get('reserved') or {}).items() if isinstance(vals, list)},
            'history': [x for x in (value.get('history') or [])[-100:] if isinstance(x, dict)],
        }
        save_json(str(_database_inventory_path(database_id)), payload)


def _validate_database_name(name: str, ignore_id: str = '') -> str:
    clean = re.sub(r'\s+', ' ', str(name or '')).strip()[:80]
    if len(clean) < 2:
        raise ValueError('Название базы должно быть от 2 до 80 символов')
    for item in _load_databases_meta()['databases']:
        if str(item.get('id')) != str(ignore_id) and str(item.get('name', '')).casefold() == clean.casefold():
            raise ValueError('База с таким названием уже существует')
    return clean


def _create_database(name: str, search_url: str = '', product_title: str = 'Ручная база') -> Dict[str, Any]:
    with _database_lock:
        clean = _validate_database_name(name)
        meta = _load_databases_meta()
        database_id = uuid.uuid4().hex[:12]
        now = _now_str()
        item = {
            'id': database_id,
            'name': clean,
            'search_url': str(search_url or '').strip(),
            'product_title': str(product_title or 'Ручная база')[:160],
            'created_at': now,
            'updated_at': now,
            'total_added': 0,
            'total_sold': 0,
        }
        _save_database_inventory(database_id, _empty_database_inventory())
        meta['databases'].append(item)
        _save_databases_meta(meta)
        _log_event('db_created', db_id=database_id, name=clean, has_lzt_url=bool(item['search_url']))
        return dict(item)


def _rename_database(database_id: str, name: str) -> Dict[str, Any]:
    with _database_lock:
        clean = _validate_database_name(name, database_id)
        meta = _load_databases_meta()
        for item in meta['databases']:
            if str(item.get('id')) == str(database_id):
                item['name'] = clean
                item['updated_at'] = _now_str()
                _save_databases_meta(meta)
                return dict(item)
    raise ValueError('База не найдена')


def _database_references(database_id: str) -> List[str]:
    with _bindings_lock:
        return [
            str(lot_id) for lot_id, b in _bindings.items()
            if str(b.get('service_type') or '') == 'database' and str(b.get('database_id') or '') == str(database_id)
        ]


def _database_stock(database_id: str) -> int:
    try:
        return len(_load_database_inventory(database_id).get('available', []))
    except Exception:
        return 0


def _database_reserved_count(database_id: str) -> int:
    try:
        inv = _load_database_inventory(database_id)
        return sum(len(v) for v in inv.get('reserved', {}).values())
    except Exception:
        return 0


def _clear_database_accounts(database_id: str) -> int:
    with _database_lock:
        inv = _load_database_inventory(database_id)
        removed = len(inv.get('available', []))
        inv['available'] = []
        inv['history'].append({'ts': _now_str(), 'event': 'clear_accounts', 'qty': removed})
        _save_database_inventory(database_id, inv)
        _log_event('db_cleared', db_id=database_id, removed=removed)
        return removed


def _clear_database_history(database_id: str) -> None:
    with _database_lock:
        inv = _load_database_inventory(database_id)
        inv['history'] = []
        _save_database_inventory(database_id, inv)


def _delete_database(database_id: str) -> bool:
    refs = _database_references(database_id)
    if refs:
        raise ValueError('База используется лотами: ' + ', '.join(refs[:10]))
    reserved = _database_reserved_count(database_id)
    if reserved:
        raise ValueError(f'В базе есть зарезервированные аккаунты: {reserved}')
    with _orders_lock:
        pending_refs = [str(oid) for oid, od in _pending.items() if str(od.get('binding', {}).get('database_id') or '') == str(database_id)]
    if pending_refs:
        raise ValueError('База используется активными заказами: ' + ', '.join(pending_refs[:10]))
    with _database_lock:
        meta = _load_databases_meta()
        before = len(meta['databases'])
        meta['databases'] = [x for x in meta['databases'] if str(x.get('id')) != str(database_id)]
        if len(meta['databases']) == before:
            return False
        _save_databases_meta(meta)
        path = _database_inventory_path(database_id)
        for p in (path, Path(str(path) + '.bak')):
            try:
                if p.exists():
                    p.unlink()
            except Exception:
                pass
        _log_event('db_deleted', db_id=database_id)
        return True


def _import_database_items(database_id: str, values: List[str], source: str = 'manual_text') -> Dict[str, Any]:
    db = _database_by_id(database_id)
    if not db:
        raise ValueError('База не найдена')
    with _database_lock:
        inv = _load_database_inventory(database_id)
        existing = set(inv.get('available', []))
        for rv in inv.get('reserved', {}).values():
            existing.update(str(v) for v in rv if str(v))
        added = []
        skipped = 0
        for raw in values:
            val = str(raw or '').strip().lstrip('\ufeff')
            if not val or val in existing:
                skipped += 1
                continue
            existing.add(val)
            added.append(val)
        if added:
            inv['available'].extend(added)
            inv['history'].append({'ts': _now_str(), 'event': 'import', 'source': str(source)[:40], 'qty': len(added), 'skipped': skipped})
            _save_database_inventory(database_id, inv)
            meta = _load_databases_meta()
            for item in meta['databases']:
                if str(item.get('id')) == str(database_id):
                    item['total_added'] = int(item.get('total_added') or 0) + len(added)
                    item['updated_at'] = _now_str()
                    break
            _save_databases_meta(meta)
            _log_event('db_imported', db_id=database_id, source=source, added=len(added), skipped=skipped, available=len(inv.get('available', [])))
        return {'ok': True, 'added': len(added), 'skipped': skipped, 'available': len(inv.get('available', []))}


def _reserve_database_items(database_id: str, order_id: str, qty: int) -> List[str]:
    if not _database_by_id(database_id):
        raise LZTApiError('DATABASE_MISSING', 'Локальная база аккаунтов не найдена', 404)
    with _database_lock:
        inv = _load_database_inventory(database_id)
        key = str(order_id)
        if inv['reserved'].get(key):
            return list(inv['reserved'][key])
        need = max(1, int(qty))
        if len(inv['available']) < need:
            raise LZTApiError('DATABASE_STOCK', f'В базе доступно {len(inv["available"])} шт., требуется {need} шт.', 409)
        vals = list(inv['available'][:need])
        inv['available'] = inv['available'][need:]
        inv['reserved'][key] = vals
        inv['history'].append({'ts': _now_str(), 'event': 'reserve', 'order_id': key, 'qty': len(vals)})
        _save_database_inventory(database_id, inv)
        return vals


def _commit_database_reservation(database_id: str, order_id: str) -> int:
    with _database_lock:
        inv = _load_database_inventory(database_id)
        vals = list(inv['reserved'].pop(str(order_id), []) or [])
        if not vals:
            return 0
        inv['history'].append({'ts': _now_str(), 'event': 'sold', 'order_id': str(order_id), 'qty': len(vals)})
        _save_database_inventory(database_id, inv)
        meta = _load_databases_meta()
        for item in meta['databases']:
            if str(item.get('id')) == str(database_id):
                item['total_sold'] = int(item.get('total_sold') or 0) + len(vals)
                item['updated_at'] = _now_str()
                break
        _save_databases_meta(meta)
        return len(vals)


def _release_database_reservation(database_id: str, order_id: str) -> int:
    with _database_lock:
        inv = _load_database_inventory(database_id)
        vals = list(inv['reserved'].pop(str(order_id), []) or [])
        if not vals:
            return 0
        inv['available'] = vals + list(inv.get('available', []))
        inv['history'].append({'ts': _now_str(), 'event': 'release', 'order_id': str(order_id), 'qty': len(vals)})
        _save_database_inventory(database_id, inv)
        return len(vals)


def _send_database_export(chat_id, database_id: str) -> bool:
    db = _database_by_id(database_id)
    if not db:
        return False
    values = _load_database_inventory(database_id).get('available', [])
    if not values:
        return False
    Path(BACKUPS_DIR).mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r'[^A-Za-z0-9_-]', '_', str(db.get('name') or 'database'))[:40] or 'database'
    path = Path(BACKUPS_DIR) / f'{safe_name}-{database_id}-{int(time.time() * 1000)}.txt'
    try:
        path.write_text('\n'.join(str(v) for v in values) + '\n', encoding='utf-8')
        return _send_document(chat_id, str(path), f"🗃 {_esc(db['name'])} · доступно {len(values)}")
    finally:
        try:
            path.unlink(missing_ok=True)
        except Exception:
            pass


def _persistent_backup_files() -> List[Tuple[Path, str]]:
    base = Path(STORAGE_DIR)
    files: List[Tuple[Path, str]] = []
    for name in _STORAGE_TYPES:
        p = base / name
        if p.exists() and p.is_file():
            files.append((p, name))
    db_dir = Path(DATABASES_DIR)
    if db_dir.exists() and db_dir.is_dir():
        for p in sorted(db_dir.glob('*.json')):
            if p.is_file():
                files.append((p, f'databases/{p.name}'))
    return files


def _create_config_backup(prefix: str = 'backup') -> Path:
    with _maintenance_lock:
        _ensure_storage_layout()
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        out = Path(BACKUPS_DIR) / f'autolzt-{prefix}-{stamp}.zip'
        with zipfile.ZipFile(out, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
            for src, arcname in _persistent_backup_files():
                zf.write(src, arcname=arcname)
        return out


def _validate_backup_archive(archive_path: Path) -> List[str]:
    with zipfile.ZipFile(archive_path, 'r') as zf:
        names = [n for n in zf.namelist() if not n.endswith('/')]
        if not names:
            raise ValueError('Архив пуст')
        valid = []
        for name in names:
            if '..' in name or name.startswith('/') or name.startswith('\\'):
                raise ValueError(f'Небезопасный путь в архиве: {name}')
            if name in _STORAGE_TYPES:
                parsed = json.loads(zf.read(name).decode('utf-8'))
                if not isinstance(parsed, _STORAGE_TYPES[name]):
                    raise ValueError(f'Неверная структура файла {name}')
                valid.append(name)
            elif name.startswith('databases/') and name.endswith('.json') and name.count('/') == 1:
                parsed = json.loads(zf.read(name).decode('utf-8'))
                if not isinstance(parsed, dict):
                    raise ValueError(f'Неверная структура файла {name}')
                valid.append(name)
        if not valid:
            raise ValueError('В архиве не найдено файлов конфигурации Auto LZT')
        return valid


def _restore_backup_archive(archive_path: Path) -> Dict[str, Any]:
    global _config, _bindings, _pending, _processed, _purchased
    with _maintenance_lock:
        valid = _validate_backup_archive(archive_path)
        pre_backup = _create_config_backup('pre-import')
        restored = 0
        with zipfile.ZipFile(archive_path, 'r') as zf:
            for name in valid:
                data = json.loads(zf.read(name).decode('utf-8'))
                _atomic_write_json(Path(STORAGE_DIR) / name, data)
                restored += 1
        with _config_lock:
            cfg = load_json(CONFIG_FILE, {})
            _config = dict(DEFAULT_CONFIG)
            _config['buyer_messages'] = dict(DEFAULT_BUYER_MESSAGES)
            if isinstance(cfg, dict):
                _config.update({k: v for k, v in cfg.items() if k in DEFAULT_CONFIG})
                msgs = dict(DEFAULT_BUYER_MESSAGES)
                if isinstance(cfg.get('buyer_messages'), dict):
                    msgs.update({str(k): str(v) for k, v in cfg['buyer_messages'].items() if k in msgs})
                _config['buyer_messages'] = msgs
        with _bindings_lock:
            _bindings = _normalize_bindings(load_json(BINDINGS_FILE, {}))
        with _orders_lock:
            p = load_json(PENDING_FILE, {})
            _pending = p if isinstance(p, dict) else {}
            pr = load_json(PROCESSED_FILE, {})
            _processed = pr if isinstance(pr, dict) else {}
        with _purchased_lock:
            pu = load_json(PURCHASED_FILE, {})
            _purchased = pu if isinstance(pu, dict) else {}
        ad = load_json(AUTO_DISABLED_FILE, {})
        _auto_disabled.clear()
        if isinstance(ad, dict):
            _auto_disabled.update(ad)
        _reset_api_runtime()
        return {'restored': restored, 'pre_backup': pre_backup.name}


def _check_restore_storage() -> List[str]:
    report = []
    defaults: Dict[str, Any] = {
        'settings.json': dict(DEFAULT_CONFIG),
        'bindings.json': {},
        'pending_orders.json': {},
        'processed_orders.json': {},
        'order_log.json': [],
        'stats.json': dict(DEFAULT_STATS),
        'auto_disabled_lots.json': {},
        'databases.json': {'schema': 1, 'databases': []},
        'purchased_items.json': {},
    }
    for name, expected in _STORAGE_TYPES.items():
        path = Path(STORAGE_DIR) / name
        if _raw_json(path, expected) is not None:
            report.append(f'✅ {name}')
        else:
            restored = _raw_json(Path(str(path) + '.bak'), expected)
            if restored is not None:
                _atomic_write_json(path, restored)
                report.append(f'♻️ {name} (восстановлен из .bak)')
            else:
                _atomic_write_json(path, defaults[name])
                report.append(f'🆕 {name} (пересоздан)')
    return report


class LZTApiError(Exception):
    def __init__(self, code: str, message: str = '', http_status: int = 0, payload: Any = None):
        self.code = str(code or 'API_ERROR')
        self.message = str(message or code or 'Ошибка LZT Market API')
        self.http_status = int(http_status or 0)
        self.payload = payload
        super().__init__(self.message)


class LZTNetworkError(Exception):
    pass


ERROR_HUMAN: Dict[str, str] = {
    'NO_API_KEY': 'API-токен LZT Market не задан в настройках плагина',
    'UNAUTHORIZED': 'API-токен LZT Market недействителен или истёк (HTTP 401)',
    'FORBIDDEN': 'Недостаточно прав у API-токена (выдайте права market в настройках LZT)',
    'INSUFFICIENT_BALANCE': 'Недостаточно средств на балансе LZT Market',
    'OUT_OF_STOCK': 'Подходящих аккаунтов на LZT Market сейчас нет в наличии',
    'ITEM_NOT_FOUND': 'Товар не найден, продан или удалён с LZT Market',
    'PRICE_CHANGED': 'Цена аккаунта изменилась выше допустимого лимита',
    'RATE_LIMITED': 'Превышен лимит запросов LZT Market API (HTTP 429)',
    'RETRY_EXHAUSTED': 'LZT Market не успел проверить аккаунт (retry_request)',
    'AUTOBUY_QUEUE': 'Аккаунт находится в очереди на автопокупку LZT Market',
    'SERVER_ERROR': 'Временная ошибка сервера LZT Market (5xx)',
    'LOSS_BLOCK': 'Цена продажи на FunPay ниже закупки (защита от убытка)',
    'QTY_LIMIT': 'Превышен лимит количества в одном заказе',
    'DATABASE_STOCK': 'В локальной базе недостаточно аккаунтов',
    'DATABASE_MISSING': 'Локальная база аккаунтов не найдена',
    'BUY_FAILED': 'Не удалось купить подходящий аккаунт на LZT Market',
}

REFUNDABLE_ERRORS = {
    'INSUFFICIENT_BALANCE', 'OUT_OF_STOCK', 'ITEM_NOT_FOUND', 'PRICE_CHANGED',
    'LOSS_BLOCK', 'QTY_LIMIT', 'DATABASE_STOCK', 'DATABASE_MISSING', 'BUY_FAILED',
}


def _error_human(err: Exception) -> str:
    if isinstance(err, LZTApiError):
        base = ERROR_HUMAN.get(err.code)
        if base:
            if err.message and err.message.lower() not in base.lower() and err.message != err.code:
                return f'{base}: {err.message}'
            return base
        return err.message or err.code
    return str(err)


def _extract_lzt_error_text(payload: Any) -> str:
    if not isinstance(payload, dict):
        return ''
    errs = payload.get('errors')
    if isinstance(errs, list) and errs:
        return '; '.join(str(x) for x in errs[:3])
    if isinstance(errs, dict) and errs:
        return '; '.join(f'{k}: {v}' for k, v in list(errs.items())[:3])
    for k in ('error_description', 'message', 'error'):
        v = payload.get(k)
        if v:
            return str(v)
    return ''


def _is_lzt_retry_request(payload: Any) -> bool:
    if not isinstance(payload, dict):
        return False
    if str(payload.get('error') or '').strip().lower() == 'retry_request':
        return True
    errs = payload.get('errors')
    if isinstance(errs, list):
        for e in errs:
            if 'retry_request' in str(e).lower():
                return True
    return False


def _is_lzt_autobuy_queue_error(err_txt: str) -> bool:
    low = str(err_txt or '').lower()
    return any(
        tok in low
        for tok in (
            'очереди на автоматическую покупку',
            'очереди на автопокупку',
            'auto-buy queue',
            'autobuy queue',
            'попробуйте повторить позднее',
            'try again later',
        )
    )


def _is_item_bought_by_me(item: Any) -> bool:
    if not isinstance(item, dict):
        return False
    buyer = item.get('buyer')
    if isinstance(buyer, dict) and buyer.get('visitorIsBuyer') is True:
        return True
    state = str(item.get('item_state') or '').lower()
    if state == 'paid' and item.get('canViewLoginData') is True:
        return True
    if state == 'paid' and isinstance(item.get('loginData'), dict) and (item['loginData'].get('login') or item['loginData'].get('raw')):
        return True
    return False


class LZTClient:
    def __init__(self, api_token: str, base_url: str = LZT_DEFAULT_BASE_URL, proxy: str = ''):
        self.api_token = str(api_token or '').strip()
        self.base_url = str(base_url or LZT_DEFAULT_BASE_URL).strip().rstrip('/')
        self.proxies = _proxy_dict(proxy)
        self.session = requests.Session()
        self.session.headers.update({
            'Accept': 'application/json',
            'User-Agent': f'FunPayCardinal-AutoLZT/{VERSION}',
        })
        if self.api_token:
            self.session.headers['Authorization'] = f'Bearer {self.api_token}'
        self._rate_lock = threading.Lock()
        self._last_req_ts = 0.0

    def _throttle(self, min_gap: float = 0.22) -> None:
        with self._rate_lock:
            now = time.time()
            wait = (self._last_req_ts + min_gap) - now
            if wait > 0:
                time.sleep(min(2.0, wait))
            self._last_req_ts = time.time()

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Any = None,
        json_body: Optional[Dict[str, Any]] = None,
        timeout: Tuple[float, float] = (10.0, 45.0),
        retry_request_max: int = 1,
        retry_delay: float = 1.5,
        check_owned_item_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        if not self.api_token:
            raise LZTApiError('NO_API_KEY', 'API-токен LZT Market не настроен', 401)
        url = f"{self.base_url}/{path.lstrip('/')}"
        headers = {'Accept': 'application/json', 'Authorization': f'Bearer {self.api_token}'}
        if json_body is not None:
            headers['Content-Type'] = 'application/json'

        attempts = max(1, int(retry_request_max))
        queue_retries = 0
        for attempt in range(attempts):
            self._throttle(0.22 if method.upper() == 'GET' else 0.5)
            try:
                resp = self.session.request(
                    method.upper(),
                    url,
                    params=params,
                    json=json_body,
                    headers=headers,
                    proxies=self.proxies,
                    timeout=timeout,
                )
            except requests.RequestException as e:
                if check_owned_item_id:
                    owned = self.check_owned_item(check_owned_item_id, retries=2, delay=3.0)
                    if owned is not None:
                        _log_event('lzt_fast_buy_recovered_owned', item_id=check_owned_item_id, after='network_timeout')
                        return {'item': owned}
                if attempt + 1 < min(attempts, 3):
                    time.sleep(1.5)
                    continue
                raise LZTNetworkError(f'Сетевая ошибка LZT Market: {e}') from e

            status = resp.status_code
            try:
                payload = resp.json() if (resp.text or '').strip() else {}
            except Exception:
                payload = {'error': (resp.text or '')[:300]}

            if status == 429:
                retry_after = 2.0
                try:
                    retry_after = max(0.8, min(12.0, float(resp.headers.get('Retry-After') or 2.0)))
                except Exception:
                    pass
                if attempt + 1 < max(attempts, 3):
                    time.sleep(retry_after)
                    continue
                raise LZTApiError('RATE_LIMITED', 'Слишком частые запросы к LZT Market API', 429, payload)

            if _is_lzt_retry_request(payload):
                if attempt + 1 < attempts:
                    time.sleep(retry_delay)
                    continue
                if check_owned_item_id:
                    owned = self.check_owned_item(check_owned_item_id, retries=2, delay=2.0)
                    if owned is not None:
                        _log_event('lzt_fast_buy_recovered_owned', item_id=check_owned_item_id, after='retry_request')
                        return {'item': owned}
                raise LZTApiError('RETRY_EXHAUSTED', 'Превышено число попыток retry_request', status, payload)

            if status >= 500:
                if check_owned_item_id:
                    owned = self.check_owned_item(check_owned_item_id, retries=2, delay=2.5)
                    if owned is not None:
                        _log_event('lzt_fast_buy_recovered_owned', item_id=check_owned_item_id, after=f'http_{status}')
                        return {'item': owned}
                if attempt + 1 < min(attempts, 3):
                    time.sleep(1.5)
                    continue
                raise LZTNetworkError(f'Сервер LZT Market вернул HTTP {status}')

            err_txt = _extract_lzt_error_text(payload)
            if status not in (200, 201) or (isinstance(payload, dict) and (payload.get('errors') or payload.get('error'))):
                if check_owned_item_id and status in (400, 403, 404):
                    owned = self.check_owned_item(check_owned_item_id, retries=1, delay=1.0)
                    if owned is not None:
                        _log_event('lzt_fast_buy_recovered_owned', item_id=check_owned_item_id, after=f'http_{status}')
                        return {'item': owned}
                if _is_lzt_autobuy_queue_error(err_txt):
                    if attempt + 1 < attempts and queue_retries < 8:
                        queue_retries += 1
                        time.sleep(2.5)
                        continue
                    raise LZTApiError('AUTOBUY_QUEUE', err_txt or 'Аккаунт в очереди на автопокупку', status, payload)
                low = err_txt.lower()
                if status == 401 or 'invalid_token' in low or 'unauthorized' in low:
                    code = 'UNAUTHORIZED'
                elif 'недостаточно средств' in low or 'insufficient' in low or 'not enough' in low or 'баланс' in low:
                    code = 'INSUFFICIENT_BALANCE'
                elif status == 404 or 'не найден' in low or 'not found' in low or 'продан' in low or 'sold' in low:
                    code = 'ITEM_NOT_FOUND'
                elif status == 403 and any(w in low for w in ('scope', 'permission', 'прав', 'доступ запрещ', 'forbidden')):
                    code = 'FORBIDDEN'
                else:
                    code = f'HTTP_{status}' if status not in (200, 201) else 'API_ERROR'
                raise LZTApiError(code, err_txt or f'HTTP {status}', status, payload)

            return payload if isinstance(payload, dict) else {'data': payload}

        raise LZTApiError('RETRY_EXHAUSTED', 'Не удалось получить ответ от LZT Market', 403)

    def check_owned_item(self, item_id: int, retries: int = 1, delay: float = 2.0) -> Optional[Dict[str, Any]]:
        for i in range(max(1, int(retries))):
            if i > 0 and delay > 0:
                time.sleep(delay)
            try:
                it = self.get_item(int(item_id))
                if _is_item_bought_by_me(it):
                    return it
            except Exception:
                continue
        return None

    def get_me(self) -> Dict[str, Any]:
        data = self._request('GET', '/me')
        return data.get('user') if isinstance(data.get('user'), dict) else data

    def get_balances(self) -> Any:
        for ep in ('/balance/exchange', '/balance'):
            try:
                return self._request('GET', ep)
            except LZTApiError as e:
                if e.http_status in (401, 403):
                    return {}
                continue
            except Exception:
                continue
        return {}

    def get_categories(self, top_queries: bool = False) -> List[Dict[str, Any]]:
        params = {'top_queries': 'true'} if top_queries else None
        data = self._request('GET', '/category', params=params)
        cats = data.get('categories') or data.get('items') or []
        return cats if isinstance(cats, list) else []

    def search_items(self, path: str, params: Any = None, page: int = 1) -> Dict[str, Any]:
        q: List[Tuple[str, str]] = []
        if isinstance(params, dict):
            for k, v in params.items():
                if v is not None and str(v) != '':
                    q.append((str(k), str(v)))
        elif isinstance(params, list):
            q = [(str(k), str(v)) for k, v in params]
        if page > 1 and not any(k == 'page' for k, _ in q):
            q.append(('page', str(page)))
        return self._request('GET', path, params=q)

    def get_item(self, item_id: int) -> Dict[str, Any]:
        data = self._request('GET', f'/{int(item_id)}')
        return data.get('item') if isinstance(data.get('item'), dict) else data

    def check_account(self, item_id: int) -> Dict[str, Any]:
        return self._request('POST', f'/{int(item_id)}/check-account', retry_request_max=15, retry_delay=1.5)

    def fast_buy(self, item_id: int, price: Optional[float] = None, balance_id: Optional[int] = None) -> Dict[str, Any]:
        body: Dict[str, Any] = {}
        if price is not None and float(price) > 0:
            body['price'] = float(price)
        if balance_id is not None and int(balance_id) > 0:
            body['balance_id'] = int(balance_id)
        return self._request(
            'POST',
            f'/{int(item_id)}/fast-buy',
            json_body=body or None,
            timeout=(10.0, 120.0),
            retry_request_max=20,
            retry_delay=1.5,
            check_owned_item_id=int(item_id),
        )

    def confirm_buy(self, item_id: int) -> Dict[str, Any]:
        return self._request('POST', f'/{int(item_id)}/confirm-buy', retry_request_max=5, retry_delay=1.0)

    def get_email_code(self, item_id: int) -> Dict[str, Any]:
        return self._request('GET', f'/{int(item_id)}/email-code', timeout=(8.0, 38.0), retry_request_max=4, retry_delay=1.5)

    def get_temp_email_password(self, item_id: int) -> Dict[str, Any]:
        return self._request('GET', f'/{int(item_id)}/temp-email-password', timeout=(6.0, 15.0), retry_request_max=2, retry_delay=0.8)

    def get_guard_code(self, item_id: int) -> Dict[str, Any]:
        return self._request('GET', f'/{int(item_id)}/guard-code', timeout=(6.0, 18.0), retry_request_max=2, retry_delay=0.8)

    def remove_mafile(self, item_id: int) -> Dict[str, Any]:
        return self._request('DELETE', f'/{int(item_id)}/mafile', timeout=(6.0, 18.0), retry_request_max=3, retry_delay=1.0)

    def get_letters2(self, email: str, password: str, limit: int = 10) -> Dict[str, Any]:
        return self._request(
            'GET',
            '/letters2',
            params={'email': email, 'password': password, 'limit': max(10, min(50, int(limit)))},
            timeout=(8.0, 38.0),
            retry_request_max=3,
            retry_delay=1.5,
        )

    def get_purchased_orders(self, page: int = 1) -> Dict[str, Any]:
        return self._request('GET', '/user/orders', params={'page': max(1, int(page))})

    def get_payments(self, page: int = 1) -> Dict[str, Any]:
        return self._request('GET', '/user/payments', params={'page': max(1, int(page))})


def _get_client() -> Optional[LZTClient]:
    global lzt_client
    token = str(cfg_get('api_token') or '').strip()
    if not token:
        lzt_client = None
        return None
    base_url = str(cfg_get('base_url') or LZT_DEFAULT_BASE_URL).strip().rstrip('/')
    proxy = str(cfg_get('proxy') or '').strip()
    if (
        lzt_client is None
        or lzt_client.api_token != token
        or lzt_client.base_url != base_url
        or lzt_client.proxies != _proxy_dict(proxy)
    ):
        lzt_client = LZTClient(token, base_url, proxy)
    return lzt_client


def _normalize_lzt_balance_title(raw_title: str, raw_type: str = '', bal_id: str = '') -> str:
    t = str(raw_title or '').strip()
    if t:
        low = t.lower()
        if low in ('main', 'default', 'balance', 'regular'):
            return 'Обычный баланс'
        if low in ('purchase', 'market', 'buy', 'market_balance', 'purchase_balance'):
            return 'Баланс для покупки аккаунтов'
        return t[:48]
    rt = str(raw_type or '').strip().lower()
    if rt in ('main', 'default', 'regular'):
        return 'Обычный баланс'
    if rt in ('purchase', 'market', 'buy'):
        return 'Баланс для покупки аккаунтов'
    return f'Баланс #{bal_id}' if bal_id else 'Баланс'


def _extract_lzt_balances(user: Dict[str, Any], bal_payload: Any) -> Tuple[float, float, List[Dict[str, Any]]]:
    main_raw = user.get('balance')
    if main_raw is None:
        main_raw = user.get('user_balance')
    main_bal = _parse_price(main_raw)

    entries: List[Dict[str, Any]] = []
    seen_ids = set()

    def _add_entry(bid_val: Any, title_val: Any, amount_val: Any, type_val: Any = '') -> None:
        bid_s = str(bid_val if bid_val is not None else '').strip()
        title = _normalize_lzt_balance_title(str(title_val or ''), str(type_val or ''), bid_s)
        amt = round(_parse_price(amount_val), 2)
        dedup_key = f'id:{bid_s}' if bid_s else f't:{title.lower()}'
        if dedup_key in seen_ids:
            return
        seen_ids.add(dedup_key)
        bid_int = int(bid_s) if bid_s.isdigit() else 0
        entries.append({
            'balance_id': bid_int,
            'key': bid_s or title.lower(),
            'title': title,
            'balance': amt,
            'type': str(type_val or ''),
        })

    def _collect_container(container: Any) -> None:
        if isinstance(container, list):
            for item in container:
                if not isinstance(item, dict):
                    continue
                bid = item.get('balance_id') if item.get('balance_id') is not None else item.get('id')
                btype = item.get('type') or item.get('balance_type') or ''
                if str(btype).lower() == 'hold' or str(item.get('name') or '').lower() == 'hold':
                    continue
                amt = None
                for ak in ('balance', 'balanceValue', 'amount', 'value', 'balance_value'):
                    if item.get(ak) is not None:
                        amt = item.get(ak)
                        break
                if amt is None:
                    continue
                title = item.get('title') or item.get('name') or item.get('balance_title') or btype
                _add_entry(bid, title, amt, btype)
        elif isinstance(container, dict):
            for k, v in container.items():
                if str(k).lower() in ('system_info', 'hold', 'currency'):
                    continue
                if isinstance(v, dict):
                    bid = v.get('balance_id') if v.get('balance_id') is not None else (v.get('id') if v.get('id') is not None else (k if str(k).isdigit() else ''))
                    btype = v.get('type') or v.get('balance_type') or (str(k) if not str(k).isdigit() else '')
                    if str(btype).lower() == 'hold':
                        continue
                    amt = None
                    for ak in ('balance', 'balanceValue', 'amount', 'value', 'balance_value'):
                        if v.get(ak) is not None:
                            amt = v.get(ak)
                            break
                    if amt is None:
                        continue
                    title = v.get('title') or v.get('name') or v.get('balance_title') or btype or k
                    _add_entry(bid, title, amt, btype)
                elif isinstance(v, (int, float, str)):
                    if re.search(r'\d', str(v)):
                        _add_entry(k if str(k).isdigit() else '', k, v, k)

    if isinstance(bal_payload, dict):
        for key in ('balances', 'items', 'data', 'wallets', 'balance_list'):
            if key in bal_payload:
                _collect_container(bal_payload.get(key))
        if not entries:
            _collect_container(bal_payload)
    elif isinstance(bal_payload, list):
        _collect_container(bal_payload)

    for ukey in ('balances', 'custom_balances', 'wallets'):
        if ukey in user and user.get(ukey):
            _collect_container(user.get(ukey))

    for extra_key, extra_title in (
        ('purchase_balance', 'Баланс для покупки аккаунтов'),
        ('market_balance', 'Баланс для покупки аккаунтов'),
        ('buy_balance', 'Баланс для покупки аккаунтов'),
    ):
        if user.get(extra_key) is not None:
            _add_entry('', extra_title, user.get(extra_key), extra_key)

    if entries:
        has_main = any(e['title'] == 'Обычный баланс' or str(e.get('type') or '').lower() in ('main', 'default') for e in entries)
        if not has_main and main_raw is not None:
            entries.insert(0, {
                'balance_id': 0,
                'key': 'main',
                'title': 'Обычный баланс',
                'balance': round(main_bal, 2),
                'type': 'main',
            })
        total = round(sum(float(e['balance']) for e in entries), 2)
    else:
        total = round(main_bal, 2)

    return total, round(main_bal, 2), entries


def _active_buy_balance_id(need_amount: float = 0.0) -> Optional[int]:
    saved = str(cfg_get('balance_id') or '').strip()
    if saved.isdigit() and int(saved) > 0:
        return int(saved)
    balances = list(_last_profile.get('balances') or [])
    if not balances:
        return None
    main_bal = float(_last_profile.get('main_balance') or 0.0)
    if need_amount > 0 and main_bal + 1e-6 >= need_amount:
        return None
    for b in balances:
        bid = int(b.get('balance_id') or 0)
        amt = float(b.get('balance') or 0.0)
        if bid > 0 and amt + 1e-6 >= max(0.01, need_amount):
            return bid
    return None


def _refresh_profile() -> Dict[str, Any]:
    client = _get_client()
    if not client:
        raise LZTApiError('NO_API_KEY', 'API-токен LZT Market не задан', 401)
    user = client.get_me()
    bal_payload = {} if isinstance(user.get('balances'), list) and user.get('balances') else client.get_balances()
    total_bal, main_bal, balances = _extract_lzt_balances(user, bal_payload)
    hold_raw = user.get('hold')
    if hold_raw is None:
        hold_raw = user.get('user_hold', 0.0)
    hold = _parse_price(hold_raw)
    cur = str(user.get('currency') or 'rub').lower()
    uname = str(user.get('username') or user.get('user_title') or '')
    uid = int(user.get('user_id') or 0)

    saved_bid = str(cfg_get('balance_id') or '').strip()
    effective_bal = total_bal
    if saved_bid.isdigit() and int(saved_bid) > 0 and balances:
        matched = next((b for b in balances if int(b.get('balance_id') or 0) == int(saved_bid)), None)
        if matched is not None:
            effective_bal = float(matched['balance'])

    _last_profile.update({
        'ts': time.time(),
        'user_id': uid,
        'username': uname,
        'balance': effective_bal,
        'total_balance': total_bal,
        'main_balance': main_bal,
        'balances': balances,
        'hold': hold,
        'currency': cur,
    })
    return dict(_last_profile)


def _binding_search_spec(binding: Dict[str, Any]) -> Tuple[str, List[Tuple[str, str]]]:
    st = str(binding.get('service_type') or 'search_url')
    max_price = float(binding.get('max_price') or 0.0)
    if st == 'search_url':
        path, params = _parse_lzt_search_url(str(binding.get('search_url') or ''))
        if max_price > 0 and not any(k == 'pmax' for k, _ in params):
            params.append(('pmax', str(int(max_price) if max_price.is_integer() else max_price)))
        return path, params
    if st == 'category':
        slug = str(binding.get('category_slug') or 'steam').strip('/')
        params: List[Tuple[str, str]] = [('order_by', 'price_to_up')]
        if max_price > 0:
            params.append(('pmax', str(int(max_price) if max_price.is_integer() else max_price)))
        origin = str(binding.get('origin') or 'any').lower()
        if origin and origin != 'any':
            params.append(('origin[]', origin))
        return f'/{slug}', params
    raise ValueError('Привязка не использует поиск LZT')


def _search_candidates_for_binding(binding: Dict[str, Any], max_age: float = 30.0, min_items: int = 1) -> List[Dict[str, Any]]:
    st = str(binding.get('service_type') or '')
    if st not in ('search_url', 'category'):
        return []
    path, params = _binding_search_spec(binding)
    cache_key = f'{path}?{urlencode(params)}'
    cached = _search_stock_cache.get(cache_key)
    if cached and (time.time() - float(cached.get('ts') or 0) < max_age) and len(cached.get('items') or []) >= min_items:
        return list(cached.get('items') or [])
    client = _get_client()
    if not client:
        return []
    max_price = float(binding.get('max_price') or 0.0)
    seen_ids = set()
    items: List[Dict[str, Any]] = []
    total_reported = 0
    max_pages = 3 if min_items > 1 else 1
    for page in range(1, max_pages + 1):
        res = client.search_items(path, params, page=page)
        raw_items = res.get('items') or []
        if page == 1:
            total_reported = int(res.get('totalItems') or len(raw_items))
        if not raw_items:
            break
        for it in raw_items:
            if not isinstance(it, dict):
                continue
            iid = int(it.get('item_id') or 0)
            if iid <= 0 or iid in seen_ids:
                continue
            if max_price > 0 and _parse_price(it.get('price')) > max_price + 1e-6:
                continue
            seen_ids.add(iid)
            items.append(it)
        if len(items) >= min_items or not res.get('hasNextPage'):
            break
    items.sort(key=lambda it: _parse_price(it.get('price')))
    _search_stock_cache[cache_key] = {'ts': time.time(), 'items': items, 'total': max(total_reported, len(items))}
    return list(items)


def _extract_email_login_url(item: Dict[str, Any]) -> str:
    if not isinstance(item, dict):
        return ''
    for k in ('emailLoginUrl', 'email_login_url', 'temp_email_url', 'email_url', 'webmail_url'):
        v = str(item.get(k) or '').strip()
        if v.startswith(('http://', 'https://')):
            return v
    ed = item.get('emailLoginData') or item.get('email_login_data')
    if isinstance(ed, dict):
        for k in ('url', 'login_url', 'webmail_url', 'webmail', 'emailLoginUrl'):
            v = str(ed.get(k) or '').strip()
            if v.startswith(('http://', 'https://')):
                return v
    return ''


def _item_has_sda(item: Dict[str, Any]) -> bool:
    if not isinstance(item, dict):
        return False
    try:
        if int(item.get('steam_mfa') or 0) == 1:
            return True
    except Exception:
        pass
    return bool(
        item.get('canManageMfa')
        or item.get('steam_mafile')
        or item.get('has_mafile')
        or item.get('item_has_mafile')
        or item.get('steam_has_mafile')
    )


def _format_lzt_credentials(item: Dict[str, Any]) -> Tuple[List[str], Dict[str, Any]]:
    lines: List[str] = []
    ed_obj = item.get('emailLoginData') or item.get('email_login_data')
    prov_raw = str(item.get('email_provider') or (ed_obj.get('provider') if isinstance(ed_obj, dict) else '') or '').strip().lower()
    meta: Dict[str, Any] = {
        'item_id': int(item.get('item_id') or 0),
        'category_id': str(item.get('category_id') or ''),
        'title': _sanitize_buyer_text(item.get('title') or item.get('title_en') or 'Аккаунт')[:120] or 'Аккаунт',
        'login': '',
        'email': '',
        'email_password': '',
        'email_provider': prov_raw,
        'email_login_url': _extract_email_login_url(item),
        'has_mafile': _item_has_sda(item),
        'meta_v': 2,
    }

    login = str(item.get('login') or '').strip()
    password = str(item.get('password') or '').strip()
    login_data = item.get('loginData')
    if isinstance(login_data, dict):
        if not login:
            login = str(login_data.get('login') or '').strip()
        if not password:
            password = str(login_data.get('password') or '').strip()
        raw_ld = str(login_data.get('raw') or '').strip()
        if raw_ld and not login and ':' in raw_ld:
            login, password = [x.strip() for x in raw_ld.split(':', 1)]
        elif raw_ld and not (login and password):
            lines.append(raw_ld)

    meta['login'] = login
    meta['password'] = password
    if login:
        lines.append(f'Логин: {login}')
    if password:
        lines.append(f'Пароль: {password}')

    em = ''
    ep = ''
    email_raw = item.get('emailLoginData') or item.get('email_login_data')
    if isinstance(email_raw, dict):
        em = str(email_raw.get('login') or email_raw.get('email') or '').strip()
        ep = str(email_raw.get('password') or '').strip()
        raw_em = str(email_raw.get('raw') or '').strip()
        if not em and raw_em:
            if ':' in raw_em:
                em, ep = [x.strip() for x in raw_em.split(':', 1)]
            else:
                em = raw_em
    elif isinstance(email_raw, str) and email_raw.strip():
        clean_em = email_raw.strip()
        if ':' in clean_em:
            em, ep = [x.strip() for x in clean_em.split(':', 1)]
        else:
            em = clean_em
    else:
        em = str(item.get('temp_email') or item.get('email') or '').strip()
        ep = str(item.get('temp_email_password') or item.get('email_password') or '').strip()

    if em:
        meta['email'] = em
        meta['email_password'] = ep
        lines.append(f'Почта: {em}')
        if ep:
            lines.append(f'Пароль от почты: {ep}')

    info = str(item.get('information') or item.get('buyer_information') or '').strip()
    if info:
        lines.append(f'Дополнительно: {info}')

    if not lines:
        lines.append('Товар успешно куплен (подробности у продавца)')

    return lines, meta


def _format_lzt_compact_line(meta: Dict[str, Any], fallback_lines: List[str]) -> str:
    login = str(meta.get('login') or '').strip()
    pw = str(meta.get('password') or '').strip()
    em = str(meta.get('email') or '').strip()
    ep = str(meta.get('email_password') or '').strip()
    parts: List[str] = []
    if login and pw:
        parts.extend([login, pw])
    elif login:
        parts.append(login)
    if em and ep:
        parts.extend([em, ep])
    elif em:
        parts.append(em)
    if parts:
        return ':'.join(parts)
    return ' | '.join(str(x).strip() for x in fallback_lines if str(x).strip())


def _enrich_lzt_item_email(client: LZTClient, item_obj: Dict[str, Any], iid: int) -> Dict[str, Any]:
    out = dict(item_obj) if isinstance(item_obj, dict) else {}
    _, meta = _format_lzt_credentials(out)
    if meta.get('email_password'):
        return out
    try:
        te = client.get_temp_email_password(iid)
        if isinstance(te, dict):
            em = str(te.get('email') or te.get('temp_email') or meta.get('email') or '').strip()
            ep = str(te.get('password') or te.get('temp_email_password') or te.get('email_password') or '').strip()
            if em and ep:
                out['emailLoginData'] = {'login': em, 'password': ep}
    except Exception:
        pass
    return out


def _replenish_database_from_lzt(database_id: str, qty: int) -> Dict[str, Any]:
    db = _database_by_id(database_id)
    if not db:
        raise ValueError('База не найдена')
    search_url = str(db.get('search_url') or '').strip()
    if not search_url:
        raise ValueError('К этой базе не привязана ссылка поиска LZT Market')
    client = _get_client()
    if not client:
        raise LZTApiError('NO_API_KEY', 'API-токен LZT Market не задан', 401)

    path, params = _parse_lzt_search_url(search_url)
    res = client.search_items(path, params)
    candidates = [it for it in (res.get('items') or []) if isinstance(it, dict) and int(it.get('item_id') or 0) > 0]
    candidates.sort(key=lambda x: _parse_price(x.get('price')))
    if not candidates:
        raise LZTApiError('OUT_OF_STOCK', 'По заданной ссылке поиска нет доступных аккаунтов', 404)

    bought_lines: List[str] = []
    total_cost = 0.0
    need = max(1, int(qty))
    for cand in candidates:
        if len(bought_lines) >= need:
            break
        iid = int(cand['item_id'])
        price = _parse_price(cand.get('price'))
        try:
            buy_res = client.fast_buy(iid, price=price if price > 0 else None, balance_id=_active_buy_balance_id(price))
            item_obj = buy_res.get('item') if isinstance(buy_res.get('item'), dict) else buy_res
            item_obj = _enrich_lzt_item_email(client, item_obj, iid)
            lines, _ = _format_lzt_credentials(item_obj)
            bought_lines.append(' | '.join(lines))
            total_cost += _parse_price(item_obj.get('price', price))
        except LZTApiError as e:
            if e.code in ('INSUFFICIENT_BALANCE', 'UNAUTHORIZED', 'FORBIDDEN'):
                if not bought_lines:
                    raise
                break
            continue

    if not bought_lines:
        raise LZTApiError('BUY_FAILED', 'Не удалось купить ни одного аккаунта по ссылке поиска', 400)
    imp = _import_database_items(database_id, bought_lines, source='lzt_market')
    _log_event('db_replenished_lzt', db_id=database_id, bought=len(bought_lines), requested=need, cost_rub=round(total_cost, 2))
    return {
        'added': imp['added'],
        'skipped': imp['skipped'],
        'available': imp['available'],
        'cost_rub': round(total_cost, 2),
        'bought': len(bought_lines),
        'requested': need,
    }


def _tg_send(chat_id, text: str, reply_markup=None) -> None:
    if not bot or not chat_id:
        return
    try:
        bot.send_message(int(chat_id), text, parse_mode='HTML', reply_markup=reply_markup, disable_web_page_preview=True)
    except Exception as e:
        logger.error(f'{LP} tg send error: {e}')


def _tg_edit(chat_id, message_id, text: str, reply_markup=None) -> None:
    if not bot or not chat_id:
        return
    if not message_id:
        _tg_send(chat_id, text, reply_markup)
        return
    try:
        bot.edit_message_text(text, int(chat_id), int(message_id), parse_mode='HTML', reply_markup=reply_markup, disable_web_page_preview=True)
    except Exception as e:
        if 'message is not modified' in str(e).lower():
            return
        _tg_send(chat_id, text, reply_markup)


def _send_document(chat_id, path: str, caption: str = '') -> bool:
    if not bot or not chat_id:
        return False
    try:
        with open(path, 'rb') as f:
            bot.send_document(int(chat_id), f, caption=caption[:1024] if caption else None, parse_mode='HTML')
        return True
    except Exception as e:
        logger.error(f'{LP} send_document error: {e}')
        return False


def _delete_user_message(message) -> bool:
    if not bot or message is None:
        return False
    chat_id = getattr(getattr(message, 'chat', None), 'id', None)
    message_id = getattr(message, 'message_id', None)
    if chat_id is None or message_id is None:
        return False
    try:
        bot.delete_message(int(chat_id), int(message_id))
        return True
    except Exception:
        return False


def _make_kb(rows: List[List[Tuple[str, str]]]):
    if not tg_types:
        return None
    kb = tg_types.InlineKeyboardMarkup()
    for row in rows:
        kb.row(*[tg_types.InlineKeyboardButton(text, callback_data=data) for text, data in row])
    return kb


def _is_authorized(user_id) -> bool:
    try:
        auth = getattr(getattr(cardinal, 'telegram', None), 'authorized_users', None)
        if isinstance(auth, dict):
            return user_id in auth or int(user_id) in auth
    except Exception:
        pass
    return True


NOTIFY_KEYS = {
    'new_order': 'notify_new_order',
    'success': 'notify_success',
    'failure': 'notify_failure',
    'error': 'notify_errors',
    'low_balance': 'notify_low_balance',
    'out_of_stock': 'notify_out_of_stock',
}


def _notify_admin(text: str, keyboard=None, etype: Optional[str] = None) -> None:
    if etype:
        if not cfg_get('notifications_enabled'):
            return
        key = NOTIFY_KEYS.get(etype)
        if key and not cfg_get(key):
            return
    if admin_chat_id:
        _tg_send(admin_chat_id, text, keyboard)


def _normalize_chat_id(raw: Any):
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw if raw > 0 else None
    text = str(raw).strip()
    if not text:
        return None
    if text.isdigit():
        val = int(text)
        return val if val > 0 else None
    return text


def _fp_send(chat_id, text: str, buyer_username: Optional[str] = None) -> bool:
    if cardinal is None:
        return False
    cid = _normalize_chat_id(chat_id)
    if not isinstance(cid, int) and buyer_username:
        try:
            chat = cardinal.account.get_chat_by_name(buyer_username, True)
            if chat:
                resolved = _normalize_chat_id(getattr(chat, 'id', None))
                if resolved is not None:
                    cid = resolved
        except Exception as e:
            logger.error(f'{LP} get_chat_by_name({buyer_username}): {e}')
    if cid is None:
        logger.error(f'{LP} нет chat_id для отправки покупателю')
        return False
    for attempt in range(3):
        try:
            try:
                cardinal.account.send_message(cid, text, chat_name=buyer_username)
            except TypeError:
                cardinal.account.send_message(cid, text)
            return True
        except Exception as e:
            logger.warning(f'{LP} fp send attempt {attempt + 1}: {e}')
            time.sleep(2 * (attempt + 1))
    return False


def _fp_send_goods_without_marker(chat_id, text: str, buyer_username: Optional[str] = None) -> bool:
    if cardinal is None:
        return False
    clean = _clean_goods_value(text)
    if not clean:
        return False
    cid = _normalize_chat_id(chat_id)
    if not isinstance(cid, int) and buyer_username:
        try:
            chat = cardinal.account.get_chat_by_name(buyer_username, True)
            if chat:
                resolved = _normalize_chat_id(getattr(chat, 'id', None))
                if resolved is not None:
                    cid = resolved
        except Exception as e:
            logger.error(f'{LP} get_chat_by_name({buyer_username}): {e}')
    if cid is None:
        logger.error(f'{LP} нет chat_id для отправки товара')
        return False

    account = cardinal.account
    if not callable(getattr(account, 'abuse_runner', None)):
        return _fp_send(cid, clean, buyer_username)

    for attempt in range(3):
        try:
            request = {
                'action': 'chat_message',
                'data': {'node': cid, 'last_message': -1, 'content': clean},
            }
            response = account.abuse_runner(chats_data={cid: buyer_username}, request=request)
            payload = response.json()
            reply = payload.get('response') if isinstance(payload, dict) else None
            if not isinstance(reply, dict) or not reply or reply.get('error') is not None:
                error = reply.get('error') if isinstance(reply, dict) else None
                raise RuntimeError(str(error or 'FunPay не подтвердил отправку товара'))

            runner = getattr(account, 'runner', None)
            msg_id = None
            if isinstance(cid, int) and runner is not None:
                for obj in payload.get('objects') or []:
                    if not isinstance(obj, dict) or obj.get('type') != 'chat_node':
                        continue
                    data = obj.get('data') or {}
                    node = data.get('node') or {}
                    if str(node.get('id')) != str(cid):
                        continue
                    msgs = data.get('messages') or []
                    if msgs and isinstance(msgs[-1], dict):
                        try:
                            msg_id = int(msgs[-1].get('id') or 0)
                        except (TypeError, ValueError):
                            msg_id = None
                    break
                if msg_id and callable(getattr(runner, 'mark_as_by_bot', None)):
                    try:
                        runner.mark_as_by_bot(cid, msg_id)
                    except Exception:
                        pass
            return True
        except Exception as e:
            logger.warning(f'{LP} goods send attempt {attempt + 1}: {e}')
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    return False


def _split_text_chunks(text: str, limit: int = BUYER_MSG_LIMIT) -> List[str]:
    clean = str(text or '').strip()
    if not clean:
        return []
    if len(clean) <= limit:
        return [clean]
    chunks: List[str] = []
    cur: List[str] = []
    cur_len = 0
    for line in clean.splitlines():
        if len(line) > limit:
            if cur:
                chunks.append('\n'.join(cur))
                cur, cur_len = [], 0
            for i in range(0, len(line), limit):
                chunks.append(line[i:i + limit])
            continue
        if cur and cur_len + len(line) + 1 > limit:
            chunks.append('\n'.join(cur))
            cur, cur_len = [], 0
        cur.append(line)
        cur_len += len(line) + 1
    if cur:
        chunks.append('\n'.join(cur))
    return chunks


def _send_goods(
    order_id: str,
    chat_id,
    buyer_username: Optional[str],
    values: List[str],
    product_title: str = '',
    qty: int = 0,
    lot_id: Optional[str] = None,
) -> Dict[str, Any]:
    order_url = f'https://funpay.com/orders/{order_id}/'
    safe_title = _sanitize_buyer_text(product_title) or 'Аккаунт'
    header = _buyer_message('goods_header', lot_id=lot_id, order_id=order_id, order_url=order_url, product_title=safe_title, qty=qty)
    clean_values = [v for x in values if (v := _clean_goods_value(x))]

    chunks: List[str] = []
    cur: List[str] = []
    cur_len = 0
    for v in clean_values:
        if len(v) > BUYER_MSG_LIMIT:
            if cur:
                chunks.append('\n'.join(cur))
                cur, cur_len = [], 0
            chunks.extend(_split_text_chunks(v, BUYER_MSG_LIMIT))
            continue
        if cur and (cur_len + len(v) + 1 > BUYER_MSG_LIMIT or len(cur) >= BUYER_MSG_MAX_LINES):
            chunks.append('\n'.join(cur))
            cur, cur_len = [], 0
        cur.append(v)
        cur_len += len(v) + 1
    if cur:
        chunks.append('\n'.join(cur))

    header_sent = _fp_send(chat_id, header, buyer_username) if header.strip() else True
    results = []
    for ch in chunks if header_sent else []:
        sent = _fp_send_goods_without_marker(chat_id, ch, buyer_username)
        results.append(sent)
        if not sent:
            break
        if len(chunks) > 1:
            time.sleep(0.5)

    goods_sent = bool(results) and len(results) == len(chunks) and all(results)
    footer = _buyer_message('goods_footer', lot_id=lot_id, order_id=order_id, order_url=order_url, product_title=safe_title, qty=qty)
    footer_sent = _fp_send(chat_id, footer, buyer_username) if (goods_sent and footer.strip()) else False
    return {
        'goods_sent': goods_sent,
        'header_sent': bool(header_sent),
        'footer_sent': bool(footer_sent),
        'goods_messages': len(chunks),
    }


def _try_refund(order_id: str) -> bool:
    try:
        cardinal.account.refund(str(order_id))
        logger.info(f'{LP} #{order_id} возврат выполнен')
        return True
    except Exception as e:
        logger.error(f'{LP} #{order_id} refund error: {e}')
        return False


class LotRequestDeferred(Exception):
    pass


def _load_lot_cooldown() -> None:
    global _lot_retry_at
    data = _raw_json(Path(COOLDOWN_FILE), dict)
    if isinstance(data, dict):
        try:
            _lot_retry_at = max(_lot_retry_at, float(data.get('retry_at') or 0.0))
        except Exception:
            pass


def _save_lot_cooldown(retry_at: float) -> None:
    try:
        _atomic_write_json(Path(COOLDOWN_FILE), {'retry_at': float(retry_at)})
    except Exception:
        pass


def _lot_call(fn, *args, **kwargs):
    global _lot_retry_at, _lot_next_at
    with _lot_request_lock:
        now = time.time()
        if now < _lot_retry_at:
            raise LotRequestDeferred(f'FunPay пауза до {int(_lot_retry_at - now)}с')
        if now < _lot_next_at:
            time.sleep(min(2.0, _lot_next_at - now))
        try:
            res = fn(*args, **kwargs)
            _lot_next_at = time.time() + 0.6
            return res
        except Exception as e:
            msg = str(e)
            if '429' in msg or 'Too Many Requests' in msg or '503' in msg:
                _lot_retry_at = time.time() + 45.0
                _save_lot_cooldown(_lot_retry_at)
                raise LotRequestDeferred(f'FunPay rate-limit: {msg[:80]}') from e
            raise


def _lot_account():
    class _LotAccount:
        def __getattr__(self, name):
            attr = getattr(cardinal.account, name)
            if callable(attr):
                return lambda *a, **kw: _lot_call(attr, *a, **kw)
            return attr
    return _LotAccount()


def _request_stock_check() -> None:
    _search_stock_cache.clear()
    _last_profile['ts'] = 0.0
    with _stock_sync_lock:
        _stock_sync_state.clear()
    _stock_wake.set()


def _get_lot_fields_safe(lot_id: str):
    try:
        return _lot_account().get_lot_fields(int(lot_id))
    except Exception as primary_error:
        if isinstance(primary_error, LotRequestDeferred):
            raise
        if BeautifulSoup is None or fp_types is None:
            raise
        try:
            response = _lot_account().method('get', f'lots/offerEdit?offer={int(lot_id)}', {}, {}, raise_not_200=True)
            parser = BeautifulSoup(response.content.decode(), 'lxml')
            form = parser.find('form', class_='form-offer-editor')
            if form is None:
                raise RuntimeError('FunPay не вернул форму редактирования лота')
            fields: Dict[str, str] = {}
            for field in form.find_all('input'):
                name = field.get('name')
                if not name:
                    continue
                if str(field.get('type') or '').lower() == 'checkbox':
                    if field.has_attr('checked'):
                        fields[str(name)] = 'on'
                    continue
                fields[str(name)] = str(field.get('value') or '')
            for field in form.find_all('textarea'):
                name = field.get('name')
                if name:
                    fields[str(name)] = str(field.text or '')
            for field in form.find_all('select'):
                name = field.get('name')
                if not name:
                    continue
                parent = field.find_parent(class_='form-group')
                classes = list(parent.get('class') or []) if parent is not None else []
                if 'hidden' in classes:
                    continue
                option = field.find('option', selected=True) or field.find('option')
                if option is not None:
                    fields[str(name)] = str(option.get('value') or '')
            fields.setdefault('offer_id', str(int(lot_id)))
            csrf = getattr(cardinal.account, 'csrf_token', None)
            if csrf and not fields.get('csrf_token'):
                fields['csrf_token'] = str(csrf)
            return fp_types.LotFields(int(lot_id), fields)
        except Exception as fallback_error:
            raise RuntimeError(f'{primary_error}; fallback: {fallback_error}') from fallback_error


def _save_lot_fields_safe(lot_fields: Any) -> None:
    csrf = getattr(getattr(cardinal, 'account', None), 'csrf_token', None)
    if csrf:
        try:
            lot_fields.csrf_token = csrf
        except Exception:
            pass
    renew = getattr(lot_fields, 'renew_fields', None)
    if callable(renew):
        renewed = renew()
        if renewed is not None:
            lot_fields = renewed
    try:
        _lot_account().save_lot(lot_fields, locale='ru')
    except TypeError:
        _lot_account().save_lot(lot_fields)


def _lot_field_title(fields: Any, lot_id: str) -> str:
    for key in ('title_ru', 'title_en', 'title', 'name', 'short_description'):
        value = getattr(fields, key, None)
        if value:
            return re.sub(r'\s+', ' ', str(value)).strip()[:120]
    return f'LOT {lot_id}'


def _parse_lot_ids(text: str) -> List[str]:
    ids: List[str] = []
    for tok in re.split(r'[\s,;]+', (text or '').strip()):
        if not tok:
            continue
        m = re.search(r'(?:id|offer)=(\d+)', tok)
        lot_id = m.group(1) if m else (tok if tok.isdigit() else None)
        if lot_id and lot_id not in ids:
            ids.append(lot_id)
    return ids


def _parse_category_ids(text: str) -> List[int]:
    ids: List[int] = []
    for tok in re.split(r'[\s,;]+', (text or '').strip()):
        if not tok:
            continue
        m = re.search(r'/(?:lots|chips)/(\d+)', tok)
        raw = m.group(1) if m else (tok if tok.isdigit() else None)
        if raw and int(raw) > 0 and int(raw) not in ids:
            ids.append(int(raw))
    return ids


def _update_cached_lot_active(lot_id: str, active: bool) -> None:
    rows = _cached_funpay_lots()
    found = False
    for row in rows:
        if str(row.get('lot_id')) == str(lot_id):
            row['active'] = bool(active)
            found = True
    if not found and str(lot_id).isdigit():
        rows.append({'lot_id': str(lot_id), 'title': f'LOT {lot_id}', 'active': bool(active)})
    _save_funpay_lot_cache(rows)


def _set_lot_active_verbose(lot_id: str, active: bool) -> Tuple[bool, str]:
    try:
        lf = _get_lot_fields_safe(str(lot_id))
        cur_active = bool(getattr(lf, 'active', None))
        if cur_active == active:
            _update_cached_lot_active(str(lot_id), active)
            return True, ''
        lf.active = active
        try:
            _save_lot_fields_safe(lf)
        except Exception as save_err:
            err_txt = str(save_err)
            if 'fields[desc][en]' in err_txt or 'английского описания' in err_txt.lower():
                lf.description_en = str(getattr(lf, 'description_ru', '') or '')
                _save_lot_fields_safe(lf)
            elif 'fields[desc][ru]' in err_txt or 'русского описания' in err_txt.lower():
                lf.description_ru = str(getattr(lf, 'description_en', '') or '')
                _save_lot_fields_safe(lf)
            else:
                raise
        _update_cached_lot_active(str(lot_id), active)
        _log_event('lot_fp_active_changed', lot_id=lot_id, active=active)
        return True, ''
    except LotRequestDeferred as e:
        return False, str(e)
    except Exception as e:
        short = _short_fp_error(e)
        logger.warning(f'{LP} set_lot_active({lot_id}, {active}): {short}')
        return False, short


def _set_lot_active(lot_id: str, active: bool) -> bool:
    ok, _ = _set_lot_active_verbose(lot_id, active)
    return ok


def _sync_lot_fp_amount(lot_id: str, binding: Dict[str, Any], stock: Optional[int] = None) -> Tuple[bool, Optional[int], str]:
    mode = str(binding.get('fp_amount_mode') or 'off').strip().lower()
    if mode not in ('by_stock', 'fixed'):
        return (False, None, '')
    if cardinal is None:
        return (False, None, 'Cardinal не готов')
    qty_per = max(1, int(binding.get('qty_per_unit') or 1))
    if stock is None:
        try:
            ok_st, st_cnt, _ = _binding_source_stock(binding, max_age=30.0)
            stock = int(st_cnt or 0) if ok_st else 0
        except Exception:
            return (False, None, 'не удалось проверить сток')
    avail_units = max(0, int(stock) // qty_per)
    if mode == 'fixed':
        target = int(binding.get('fp_amount_value') or 1) if avail_units > 0 else 0
    else:
        target = min(9999, avail_units)
    try:
        lf = _get_lot_fields_safe(str(lot_id))
        cur_amt = getattr(lf, 'amount', None)
        cur_act = bool(getattr(lf, 'active', True))
        need_act = target > 0 and bool(binding.get('enabled', True))
        if cur_amt == target and (not need_act or cur_act):
            return (True, target, '')
        lf.amount = target
        if need_act:
            lf.active = True
        try:
            _save_lot_fields_safe(lf)
        except Exception as save_err:
            err_txt = str(save_err)
            if 'fields[desc][en]' in err_txt or 'английского описания' in err_txt.lower():
                lf.description_en = str(getattr(lf, 'description_ru', '') or '')
                _save_lot_fields_safe(lf)
            elif 'fields[desc][ru]' in err_txt or 'русского описания' in err_txt.lower():
                lf.description_ru = str(getattr(lf, 'description_en', '') or '')
                _save_lot_fields_safe(lf)
            else:
                raise
        if need_act:
            _update_cached_lot_active(str(lot_id), True)
        _log_event('lot_fp_amount_synced', lot_id=lot_id, mode=mode, amount=target)
        return (True, target, '')
    except LotRequestDeferred as e:
        return (False, None, str(e))
    except Exception as e:
        short = _short_fp_error(e)
        logger.warning(f'{LP} sync_lot_fp_amount({lot_id}): {short}')
        return (False, None, short)


def _delete_lot_fp(lot_id: str) -> bool:
    try:
        lid_int = int(lot_id)
    except Exception:
        return False
    try:
        acc = _lot_account()
        if hasattr(cardinal.account, 'delete_lot'):
            acc.delete_lot(lid_int)
            return True
    except LotRequestDeferred:
        return False
    except Exception as e:
        logger.warning(f'{LP} delete_lot({lot_id}): {e}')
    try:
        csrf = getattr(getattr(cardinal, 'account', None), 'csrf_token', '') or ''
        if fp_types is not None and hasattr(fp_types, 'LotFields'):
            _save_lot_fields_safe(fp_types.LotFields(lid_int, {'csrf_token': csrf, 'offer_id': str(lid_int), 'deleted': '1'}))
            return True
    except Exception as e:
        logger.warning(f'{LP} delete_lot fallback({lot_id}): {e}')
    return False


def _short_fp_error(err: Exception) -> str:
    raw = str(err or '')
    m_json = re.search(r'Текст ответа:\s*(\{.*\})', raw, re.DOTALL)
    if m_json:
        try:
            data = json.loads(m_json.group(1).strip())
            errs = data.get('errors')
            if isinstance(errs, list) and errs:
                parts = [str(e[1] if isinstance(e, list) and len(e) > 1 else e) for e in errs[:2]]
                return '; '.join(parts)[:220]
            if data.get('error'):
                return str(data['error'])[:220]
        except Exception:
            pass
    first = raw.splitlines()[0] if raw else 'неизвестная ошибка FunPay'
    return first[:220]


def _sync_lot_meta(lot_id: str) -> Tuple[Optional[str], Optional[str], str, Optional[str]]:
    try:
        lf = _get_lot_fields_safe(str(lot_id))
    except Exception as e:
        return (None, None, '', f'не удалось прочитать лот: {_short_fp_error(e)}')
    title_ru = str(getattr(lf, 'title_ru', '') or '').strip()
    title_en = str(getattr(lf, 'title_en', '') or '').strip()
    title = title_ru or title_en
    desc_ru = str(getattr(lf, 'description_ru', '') or '')
    desc_en = str(getattr(lf, 'description_en', '') or '')
    clean_ru = TAG_RE.sub('', desc_ru).strip()
    clean_en = TAG_RE.sub('', desc_en).strip()
    if clean_ru != desc_ru.strip() or clean_en != desc_en.strip():
        try:
            lf.description_ru = clean_ru
            if desc_en:
                lf.description_en = clean_en
            _save_lot_fields_safe(lf)
        except Exception:
            pass
    _update_cached_lot_active(str(lot_id), bool(getattr(lf, 'active', True)))
    return (title or None, title_en or None, _norm_title(clean_ru), None)


def _apply_lot_sync(lot_id: str, binding: Dict[str, Any]) -> str:
    title, title_en, desc_norm, err = _sync_lot_meta(lot_id)
    with _bindings_lock:
        if lot_id in _bindings:
            if title:
                _bindings[lot_id]['lot_name'] = title
            if title_en:
                _bindings[lot_id]['lot_name_en'] = title_en
            if desc_norm:
                _bindings[lot_id]['lot_desc_norm'] = desc_norm
            _save_bindings()
    if title:
        return f'🏷 Название: «{_esc(title)}»'
    if err:
        return f'⚠️ {_esc(err)}'
    return ''


def _ignored_lot_ids() -> set:
    raw = cfg_get('ignored_lot_ids')
    if not isinstance(raw, (list, tuple, set)):
        return set()
    return {str(v) for v in raw if str(v).isdigit()}


def _is_lot_ignored(lot_id: str) -> bool:
    return str(lot_id) in _ignored_lot_ids()


def _set_lot_ignored(lot_id: str, ignored: bool) -> None:
    lot_id = str(lot_id)
    values = _ignored_lot_ids()
    if ignored:
        if lot_id.isdigit():
            values.add(lot_id)
    else:
        values.discard(lot_id)
    cfg_set('ignored_lot_ids', sorted(values, key=int))


def _cached_funpay_lots() -> List[Dict[str, Any]]:
    raw = cfg_get('lot_cache')
    ignored = _ignored_lot_ids()
    rows: Dict[str, Dict[str, Any]] = {}
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict) and str(item.get('lot_id', '')).isdigit() and str(item.get('lot_id')) not in ignored:
                rows[str(item['lot_id'])] = dict(item)
    with _bindings_lock:
        for lot_id, binding in _bindings.items():
            if str(lot_id) in ignored:
                continue
            if str(lot_id) not in rows:
                rows[str(lot_id)] = {
                    'lot_id': str(lot_id),
                    'title': binding.get('lot_name') or f'LOT {lot_id}',
                    'active': bool(binding.get('enabled', True)),
                }
    return sorted(rows.values(), key=lambda x: (str(x.get('title', '')).casefold(), int(x.get('lot_id', 0))))


def _save_funpay_lot_cache(rows: List[Dict[str, Any]]) -> None:
    clean = []
    seen = set()
    ignored = _ignored_lot_ids()
    for item in rows:
        lot_id = str(item.get('lot_id') or '')
        if not lot_id.isdigit() or lot_id in seen or lot_id in ignored:
            continue
        seen.add(lot_id)
        clean.append({
            'lot_id': lot_id,
            'title': str(item.get('title') or f'LOT {lot_id}')[:120],
            'active': bool(item.get('active', True)),
        })
    cfg_set('lot_cache', clean)


def _cache_funpay_lot(item: Dict[str, Any]) -> None:
    lot_id = str(item.get('lot_id') or '')
    if _is_lot_ignored(lot_id):
        return
    rows = {str(x.get('lot_id')): dict(x) for x in _cached_funpay_lots()}
    rows[lot_id] = dict(item)
    _save_funpay_lot_cache(list(rows.values()))


def _remove_lot_from_plugin(lot_id: str) -> None:
    lot_id = str(lot_id)
    with _bindings_lock:
        _bindings.pop(lot_id, None)
        _save_bindings()
    _reset_lot_buyer_messages(lot_id)
    _auto_disabled.pop(lot_id, None)
    _save_auto_disabled()
    rows = [item for item in _cached_funpay_lots() if str(item.get('lot_id')) != lot_id]
    _save_funpay_lot_cache(rows)
    _set_lot_ignored(lot_id, True)
    _log_event('lot_removed', lot_id=lot_id)


def _validate_funpay_lot(lot_id: str) -> Dict[str, Any]:
    if cardinal is None or not str(lot_id).isdigit():
        raise ValueError('Некорректный LOT ID')
    fields = _get_lot_fields_safe(str(lot_id))
    item = {
        'lot_id': str(lot_id),
        'title': _lot_field_title(fields, str(lot_id)),
        'active': bool(getattr(fields, 'active', True)),
    }
    _cache_funpay_lot(item)
    return item


def _discover_funpay_lots(category_ids: Optional[List[int]] = None) -> Dict[str, Any]:
    global _last_lot_discovery_ts, _last_lot_discovery_report
    if cardinal is None:
        raise ValueError('Cardinal ещё не инициализирован')
    ids = set()
    objects: Dict[str, Any] = {}
    new_discovered_ids = set()
    account = _lot_account()

    if category_ids:
        target_cats = {int(c) for c in category_ids if int(c) > 0}
        target_subcats = set(target_cats)
        for cid in list(target_cats):
            try:
                cat_obj = account.get_category(cid)
                if cat_obj is not None:
                    for sub in getattr(cat_obj, 'subcategories', None) or []:
                        sid = getattr(sub, 'id', None)
                        if sid and int(sid) > 0:
                            target_subcats.add(int(sid))
            except Exception:
                pass

        for sid in sorted(target_subcats):
            try:
                lots_list = account.get_my_subcategory_lots(sid) or []
                for lot_obj in lots_list:
                    lid = getattr(lot_obj, 'id', None)
                    if lid is not None and str(lid).isdigit() and int(lid) > 0:
                        lid_s = str(int(lid))
                        ids.add(lid_s)
                        new_discovered_ids.add(lid_s)
                        objects[lid_s] = lot_obj
            except Exception as e:
                logger.warning(f'{LP} get_my_subcategory_lots({sid}): {e}')

        profile = getattr(cardinal, 'tg_profile', None) or getattr(cardinal, 'profile', None)
        if profile and callable(getattr(profile, 'get_sorted_lots', None)):
            try:
                by_sub = profile.get_sorted_lots(2) or {}
                for sub_obj, sub_lots in by_sub.items():
                    sid = getattr(sub_obj, 'id', sub_obj)
                    parent_id = getattr(getattr(sub_obj, 'category', None), 'id', None)
                    match = (
                        (str(sid).isdigit() and int(sid) in target_subcats)
                        or (parent_id is not None and str(parent_id).isdigit() and int(parent_id) in target_cats)
                    )
                    if not match:
                        continue
                    lot_iter = sub_lots.values() if isinstance(sub_lots, dict) else (sub_lots or [])
                    for lot_obj in lot_iter:
                        lid = getattr(lot_obj, 'id', None)
                        if lid is not None and str(lid).isdigit() and int(lid) > 0:
                            lid_s = str(int(lid))
                            ids.add(lid_s)
                            new_discovered_ids.add(lid_s)
                            objects.setdefault(lid_s, lot_obj)
            except Exception:
                pass

        for lid_s in new_discovered_ids:
            if _is_lot_ignored(lid_s):
                _set_lot_ignored(lid_s, False)

    for item in _cached_funpay_lots():
        lot_id = str(item.get('lot_id') or '')
        if lot_id.isdigit():
            ids.add(lot_id)
            objects.setdefault(
                lot_id,
                SimpleNamespace(id=int(lot_id), title_ru=item.get('title') or f'LOT {lot_id}', active=item.get('active', True)),
            )
    with _bindings_lock:
        ids.update(str(x) for x in _bindings.keys() if str(x).isdigit())

    found = []
    errors = 0
    ignored = _ignored_lot_ids()
    for lot_id in sorted(ids, key=int):
        if lot_id in ignored:
            continue
        obj = objects.get(lot_id)
        if obj is not None and (getattr(obj, 'title_ru', None) or getattr(obj, 'description', None)):
            found.append({
                'lot_id': lot_id,
                'title': _lot_field_title(obj, lot_id),
                'active': bool(getattr(obj, 'active', True)),
            })
            continue
        try:
            fields = account.get_lot_fields(int(lot_id))
            found.append({
                'lot_id': lot_id,
                'title': _lot_field_title(fields, lot_id),
                'active': bool(getattr(fields, 'active', True)),
            })
        except Exception:
            if obj is not None:
                found.append({
                    'lot_id': lot_id,
                    'title': _lot_field_title(obj, lot_id),
                    'active': bool(getattr(obj, 'active', True)),
                })
            else:
                errors += 1

    _save_funpay_lot_cache(found)
    report = {'found': len(found), 'matched': len(new_discovered_ids), 'errors': errors}
    _last_lot_discovery_ts = time.time()
    _last_lot_discovery_report = report
    return report


def _bulk_lot_ids() -> List[str]:
    ids = {str(item.get('lot_id')) for item in _cached_funpay_lots() if str(item.get('lot_id') or '').isdigit()}
    with _bindings_lock:
        ids.update(str(lot_id) for lot_id in _bindings if str(lot_id).isdigit() and not _is_lot_ignored(str(lot_id)))
    return sorted(ids, key=int)


def _bulk_forget_lots(lot_ids: List[str]) -> int:
    targets = {str(lot_id) for lot_id in lot_ids if str(lot_id).isdigit()}
    if not targets:
        return 0
    with _bindings_lock:
        for lot_id in targets:
            _bindings.pop(lot_id, None)
        _save_bindings()
    for lot_id in targets:
        _auto_disabled.pop(lot_id, None)
    _save_auto_disabled()
    rows = [item for item in _cached_funpay_lots() if str(item.get('lot_id')) not in targets]
    _save_funpay_lot_cache(rows)
    ignored = _ignored_lot_ids()
    ignored.update(targets)
    cfg_set('ignored_lot_ids', sorted(ignored, key=int))
    return len(targets)


def _configure_lot_binding(lot_id: str, payload: Dict[str, Any]) -> Tuple[Dict[str, Any], str]:
    lot_id = str(lot_id)
    _set_lot_ignored(lot_id, False)
    lot = next((x for x in _cached_funpay_lots() if str(x.get('lot_id')) == lot_id), None)
    with _bindings_lock:
        prev = _bindings.get(lot_id) or {}
        merged = dict(prev)
        merged.update(payload)
        merged['lot_name'] = merged.get('lot_name') or (lot.get('title') if lot else '') or f'LOT {lot_id}'
        merged.setdefault('enabled', True)
        if not (isinstance(merged.get('tag_num'), int) and merged['tag_num'] > 0):
            merged['tag_num'] = _next_tag_num_locked()
        binding = _normalize_binding(merged)
        _bindings[lot_id] = binding
        _save_bindings()
    sync_report = _apply_lot_sync(lot_id, binding)
    _log_event('lot_bound', lot_id=lot_id, service=binding.get('service_type'), title=binding.get('product_title'), tag=_binding_tag_str(lot_id, binding))
    _request_stock_check()
    return binding, sync_report


def _configured_bindings() -> Dict[str, Dict[str, Any]]:
    with _bindings_lock:
        return {str(k): _normalize_binding(v) for k, v in _bindings.items() if isinstance(v, dict) and v.get('enabled', True)}


def _object_value(value: Any, key: str):
    if isinstance(value, dict):
        return value.get(key)
    return getattr(value, key, None)


def _lot_id_text(value: Any) -> Optional[str]:
    if value is None or isinstance(value, bool):
        return None
    try:
        text = str(value).strip()
    except Exception:
        return None
    return text if text.isdigit() and int(text) > 0 else None


def _direct_lot_id_candidates(value: Any, prefix: str) -> List[Tuple[str, str]]:
    result = []
    candidate = _lot_id_text(_object_value(value, 'lot_id'))
    if candidate:
        result.append((f'{prefix}.lot_id', candidate))
    lot = _object_value(value, 'lot')
    scalar = _lot_id_text(lot)
    if scalar:
        result.append((f'{prefix}.lot', scalar))
    else:
        nested = _lot_id_text(_object_value(lot, 'id'))
        if nested:
            result.append((f'{prefix}.lot.id', nested))
    return result


def _lot_id_candidates(value: Any, prefix: str, depth: int = 0, seen=None) -> List[Tuple[str, str]]:
    if value is None or depth > 3:
        return []
    if seen is None:
        seen = set()
    marker = id(value)
    if marker in seen:
        return []
    seen.add(marker)
    result = []
    for key in ('lot_id', 'offer_id'):
        candidate = _lot_id_text(_object_value(value, key))
        if candidate:
            result.append((f'{prefix}.{key}', candidate))
    for key in ('lot', 'offer', 'node', 'fields', 'data'):
        child = _object_value(value, key)
        if child is None:
            continue
        scalar = _lot_id_text(child)
        if scalar and key in ('lot', 'offer'):
            result.append((f'{prefix}.{key}', scalar))
            continue
        child_id = _lot_id_text(_object_value(child, 'id'))
        if child_id and key in ('lot', 'offer'):
            result.append((f'{prefix}.{key}.id', child_id))
        result.extend(_lot_id_candidates(child, f'{prefix}.{key}', depth + 1, seen))
    unique = []
    known = set()
    for pair in result:
        if pair not in known:
            known.add(pair)
            unique.append(pair)
    return unique


def _candidate_kind(source: str) -> str:
    path = str(source or '').lower()
    if path.endswith('.lot_id') or path.endswith('.lot') or path.endswith('.lot.id'):
        return 'lot'
    if path.endswith('.offer_id') or path.endswith('.offer') or path.endswith('.offer.id'):
        return 'offer'
    return ''


def _select_unambiguous_lot_candidate(candidates: List[Tuple[str, str]], oid: str, kind: str):
    unique = {}
    for source, lot_id in candidates:
        unique.setdefault(str(lot_id), source)
    if not unique or len(unique) != 1:
        return None
    lot_id, source = next(iter(unique.items()))
    return (lot_id, source)


def _order_texts(value: Any) -> List[str]:
    result = []
    for attr in ('full_description', 'description', 'short_description', 'title'):
        raw = _object_value(value, attr)
        if raw:
            text = _clean_text(str(raw))
            if text and text not in result:
                result.append(text)
    return result


def _strip_qty_suffix(text: str) -> str:
    return re.sub(r'(?:[,·|]\s*)?(?:x|×)?\s*\d+\s*(?:шт\.?|штука|штуки|штук|pcs?\.?|items?)$', '', _clean_text(text), flags=re.IGNORECASE).strip()


def _binding_exact_titles(bindings: Dict[str, Dict[str, Any]]) -> Dict[str, set]:
    result = {str(key): set() for key in bindings}
    cache = {str(item.get('lot_id')): str(item.get('title') or '') for item in _cached_funpay_lots() if isinstance(item, dict)}
    for key, binding in bindings.items():
        for raw in (binding.get('lot_name'), binding.get('lot_name_en'), cache.get(str(key))):
            text = _strip_qty_suffix(str(raw or '')).casefold()
            if text:
                result[str(key)].add(text)
    return result


def _find_binding(order, event) -> Tuple[Optional[str], Optional[Dict[str, Any]], Any]:
    bindings = _configured_bindings()
    if not bindings:
        return (None, None, None)

    oid = str(_object_value(order, 'id') or '')
    direct_candidates = _direct_lot_id_candidates(order, 'order') + _direct_lot_id_candidates(event, 'event')
    full_order = None
    selected = _select_unambiguous_lot_candidate(direct_candidates, oid, 'direct_lot_id')
    all_candidates = list(direct_candidates)

    if selected is None and not direct_candidates:
        recursive = _lot_id_candidates(order, 'order') + _lot_id_candidates(event, 'event')
        lot_cands = [(s, lid) for s, lid in recursive if _candidate_kind(s) == 'lot']
        offer_cands = [(s, lid) for s, lid in recursive if _candidate_kind(s) == 'offer']
        all_candidates.extend(recursive)
        if lot_cands:
            selected = _select_unambiguous_lot_candidate(lot_cands, oid, 'nested_lot_id')
        elif offer_cands:
            selected = _select_unambiguous_lot_candidate(offer_cands, oid, 'offer_id')

        if not recursive and cardinal is not None and getattr(cardinal, 'account', None) is not None and oid:
            try:
                full_order = cardinal.account.get_order(oid)
                full_direct = _direct_lot_id_candidates(full_order, 'get_order')
                if full_direct:
                    all_candidates.extend(full_direct)
                    selected = _select_unambiguous_lot_candidate(full_direct, oid, 'get_order_lot_id')
                else:
                    full_rec = _lot_id_candidates(full_order, 'get_order')
                    all_candidates.extend(full_rec)
                    fl = [(s, lid) for s, lid in full_rec if _candidate_kind(s) == 'lot']
                    fo = [(s, lid) for s, lid in full_rec if _candidate_kind(s) == 'offer']
                    if fl:
                        selected = _select_unambiguous_lot_candidate(fl, oid, 'get_order_nested_lot_id')
                    elif fo:
                        selected = _select_unambiguous_lot_candidate(fo, oid, 'get_order_offer_id')
            except Exception as e:
                logger.warning(f'{LP} get_order({oid}) для матчинга: {e}')

    if selected is not None:
        lot_id, source = selected
        if lot_id in bindings:
            binding = bindings[lot_id]
            _log_event('binding_match', order_id=oid or '?', lot_id=lot_id, source=source, service=binding.get('service_type'))
            return (lot_id, binding, full_order)
        return (None, None, full_order)

    if all_candidates:
        return (None, None, full_order)

    texts = _order_texts(order)
    if full_order is not None:
        for t in _order_texts(full_order):
            if t not in texts:
                texts.append(t)

    narrowed_keys: Optional[set] = None
    for txt in texts:
        m = TAG_RE.search(txt or '')
        if not m:
            continue
        tag_num_str = m.group(1)
        if tag_num_str and tag_num_str in bindings:
            _log_event('binding_match', order_id=oid or '?', lot_id=tag_num_str, source='description_lot_tag')
            return (tag_num_str, bindings[tag_num_str], full_order)
        if tag_num_str and tag_num_str.isdigit():
            tnum = int(tag_num_str)
            matches = [(k, b) for k, b in bindings.items() if int(b.get('tag_num') or 0) == tnum]
            if len(matches) == 1:
                lot_id, binding = matches[0]
                _log_event('binding_match', order_id=oid or '?', lot_id=lot_id, source='description_tag_num')
                return (lot_id, binding, full_order)
            if len(matches) > 1:
                narrowed_keys = {k for k, _ in matches}

    pool = {k: bindings[k] for k in narrowed_keys} if narrowed_keys else bindings
    exact_titles = _binding_exact_titles(pool)
    for txt in texts:
        exact = _strip_qty_suffix(txt).casefold()
        if not exact:
            continue
        matches = [key for key, names in exact_titles.items() if exact in names]
        if len(matches) == 1:
            key = matches[0]
            _log_event('binding_match', order_id=oid or '?', lot_id=key, source='exact_title')
            return (key, pool[key], full_order)

    for txt in texts:
        segs = [_strip_qty_suffix(s).casefold() for s in str(txt or '').split(',') if s.strip()]
        if not segs:
            continue
        seg_set = set(segs)
        matches = [key for key, names in exact_titles.items() if names and (names & seg_set)]
        if len(matches) == 1:
            key = matches[0]
            _log_event('binding_match', order_id=oid or '?', lot_id=key, source='segment_title')
            return (key, pool[key], full_order)

    if cfg_get('match_by_title') or narrowed_keys:
        for txt in texts:
            norm = _norm_title(txt)
            if not norm:
                continue
            matches = [
                k for k, b in pool.items()
                if (b.get('lot_name') and _norm_title(b['lot_name']) == norm)
                or (b.get('lot_name_en') and _norm_title(b['lot_name_en']) == norm)
                or (b.get('lot_desc_norm') and len(b['lot_desc_norm']) >= 8 and b['lot_desc_norm'] == norm)
            ]
            if len(matches) == 1:
                key = matches[0]
                _log_event('binding_match', order_id=oid or '?', lot_id=key, source='normalized_meta')
                return (key, pool[key], full_order)

    return (None, None, full_order)


def _binding_source_stock(binding: Dict[str, Any], max_age: float = 60.0) -> Tuple[bool, Optional[int], Optional[float]]:
    st = str(binding.get('service_type') or 'search_url')
    need = max(1, int(binding.get('qty_per_unit') or 1))
    if st == 'database':
        db_id = str(binding.get('database_id') or '')
        if not db_id or not _database_by_id(db_id):
            return (False, 0, None)
        stock = _database_stock(db_id)
        return (stock >= need, stock, 0.0)
    if st == 'item_id':
        iid = int(binding.get('item_id') or 0)
        client = _get_client()
        if iid <= 0 or not client:
            return (False, 0, None)
        try:
            it = client.get_item(iid)
            state = str(it.get('item_state') or '').lower()
            avail = state == 'active' and not it.get('buyer_user_id') and it.get('canBuyItem') is not False
            price = _parse_price(it.get('price'))
            return (avail, 1 if avail else 0, price if price > 0 else None)
        except LZTApiError as e:
            low = str(e.message or '').lower()
            if e.code in ('ITEM_NOT_FOUND', 'HTTP_404', 'FORBIDDEN') or any(w in low for w in ('продан', 'удалён', 'удален', 'закрыт', 'не найден', 'not found', 'sold', 'deleted', 'closed')):
                return (False, 0, None)
            raise
    if st in ('search_url', 'category'):
        items = _search_candidates_for_binding(binding, max_age=max_age)
        cnt = len(items)
        min_p = _parse_price(items[0].get('price')) if items else None
        return (cnt >= need, cnt, min_p)
    return (False, 0, None)


def _check_loss_protection(order_price_rub: float, currency: str, cost_rub: float) -> None:
    if not cfg_get('loss_protection'):
        return
    if currency not in ('', 'rub', '₽') or order_price_rub <= 0 or cost_rub <= 0:
        return
    min_margin = max(0.0, float(cfg_get('loss_min_margin_percent') or 0.0))
    required = cost_rub * (1.0 + min_margin / 100.0)
    if order_price_rub < required:
        raise LZTApiError(
            'LOSS_BLOCK',
            f'Продажа {order_price_rub:.2f} ₽ < минимум {required:.2f} ₽ (закупка {cost_rub:.2f} ₽, маржа {min_margin:.0f}%)',
            400,
        )


def _finish_order(oid: str, status: str, cost_rub: float = 0.0, extra: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    with _orders_lock:
        od = _pending.pop(oid, None)
        _processed[oid] = time.time()
        _prune_processed_locked()
        _save_orders_state()
    if od:
        entry = {
            'order_id': oid,
            'lot_id': od.get('lot_id', ''),
            'service_type': od.get('service_type', ''),
            'product_title': od.get('product_title', ''),
            'buyer': od.get('buyer', ''),
            'qty': od.get('qty', 1),
            'price_rub': od.get('price_rub', 0.0),
            'cost_rub': round(float(cost_rub or od.get('cost_rub') or 0.0), 2),
            'lzt_item_ids': od.get('lzt_item_ids') or [],
            'status': status,
            'finished_at': _now_str(),
        }
        if extra:
            entry.update(extra)
        _append_order_log(entry)
    return od


def _manual_check(oid: str, reason: str) -> None:
    with _orders_lock:
        od = _pending.get(oid)
        if not od:
            return
        od['step'] = 'manual_check'
        od['error_hold'] = True
        od['error'] = str(reason)[:500]
        _save_orders_state()
    _log_event('order_manual_check', level=logging.WARNING, order_id=oid, reason=reason)
    _fp_send(od['chat_id'], _buyer_message('delay', lot_id=od.get('lot_id'), order_id=oid, product_title=od.get('product_title', ''), reason=reason), od.get('buyer'))
    kb = _make_kb([
        [('🔄 Повторить выполнение', f'lzt_ord_retry:{oid}')],
        [('✅ Отметить выполненным', f'lzt_ord_done:{oid}'), ('💸 Возврат FunPay', f'lzt_ord_refund:{oid}')],
    ])
    _notify_admin(
        f"⚠️ <b>Заказ #{_esc(oid)} требует проверки</b>\n"
        f"📦 {_esc(od.get('product_title'))}\n"
        f"👤 {_esc(od.get('buyer'))}\n"
        f"❗ {_esc(reason[:300])}",
        keyboard=kb,
        etype='failure',
    )


def _fail_order(oid: str, err: Exception) -> None:
    with _orders_lock:
        od = _pending.get(oid)
        if not od:
            return
        chat_id = od.get('chat_id')
        buyer = od.get('buyer')
        title = od.get('product_title', '')
        lot_id = od.get('lot_id')
        qty = max(1, int(od.get('qty') or 1))
        already_bought = bool(od.get('lzt_item_ids'))
        code = getattr(err, 'code', 'ERROR')
    reason = _error_human(err)
    _record_fail()
    _log_event('order_failed', level=logging.ERROR, order_id=oid, code=code, reason=reason)

    if code in ('ITEM_NOT_FOUND', 'OUT_OF_STOCK') and lot_id and cfg_get('auto_lots_by_stock'):
        if _set_lot_active(str(lot_id), False):
            _auto_disabled[str(lot_id)] = {'reason': reason[:120], 'at': _now_str()}
            _save_auto_disabled()
            _log_event('lot_auto_disabled', lot_id=lot_id, reason=reason[:120])

    if qty > 1 and not already_bought and code in ('OUT_OF_STOCK', 'ITEM_NOT_FOUND', 'INSUFFICIENT_BALANCE', 'LOSS_BLOCK', 'DATABASE_STOCK', 'QTY_LIMIT'):
        can_refund = True
    elif code in ('ITEM_NOT_FOUND', 'OUT_OF_STOCK'):
        sold_action = str(cfg_get('sold_item_action') or 'wait_seller').strip().lower()
        can_refund = sold_action == 'auto_refund'
    else:
        can_refund = bool(cfg_get('auto_refund_enabled')) and code in REFUNDABLE_ERRORS

    if can_refund and _try_refund(oid):
        _finish_order(oid, 'REFUNDED', 0.0, {'error': reason})
        _fp_send(chat_id, _buyer_message('refund', lot_id=lot_id, order_id=oid, product_title=title, reason=reason), buyer)
        _notify_admin(
            f"💸 <b>Заказ #{_esc(oid)} - автовозврат</b>\n"
            f"📦 {_esc(title)}\n"
            f"👤 {_esc(buyer)}\n"
            f"❗ {_esc(reason[:300])}",
            etype='failure',
        )
        return

    _manual_check(oid, reason)


def _apply_after_sale_action(lot_id: str, order_id: str, qty: int = 1) -> None:
    lid = str(lot_id or '').strip()
    if not lid:
        return
    with _bindings_lock:
        b = _bindings.get(lid)
        if not isinstance(b, dict):
            return
        mode = str(b.get('after_sale_mode') or 'keep').strip().lower()
        if mode == 'keep':
            return
        if mode == 'delete_after':
            should_delete = True
            reason = f'удаление сразу после покупки (#{order_id})'
        elif mode == 'by_count':
            limit = max(1, int(b.get('after_sale_limit') or 1))
            new_cnt = int(b.get('after_sale_count') or 0) + max(1, int(qty or 1))
            b['after_sale_count'] = new_cnt
            _save_bindings()
            should_delete = new_cnt >= limit
            reason = f'достигнут лимит продаж {new_cnt}/{limit} (#{order_id})'
        else:
            return
    if should_delete:
        ok_fp = _delete_lot_fp(lid)
        _remove_lot_from_plugin(lid)
        _log_event('lot_after_sale_deleted', lot_id=lid, order_id=order_id, mode=mode, ok_fp=ok_fp)
        _notify_admin(
            f"🗑 <b>Временный лот #{_esc(lid)} удалён</b>\n"
            f"Причина: {_esc(reason)}" + ('' if ok_fp else '\n⚠️ FunPay не подтвердил удаление лота, проверьте вручную.'),
            etype='out_of_stock',
        )


def _complete_order_success(oid: str, cost_rub: float, extra_info: str = '') -> None:
    od = _finish_order(oid, 'COMPLETED', cost_rub)
    if not od:
        return
    item_key = f"{od.get('service_type')}:{od.get('lot_id') or od.get('product_title')}"
    _record_sale(
        item_key,
        str(od.get('product_title') or ''),
        int(od.get('qty') or 1),
        float(od.get('price_rub') or 0.0) if od.get('currency') in ('', 'rub', '₽') else 0.0,
        float(cost_rub or 0.0),
        service_type=str(od.get('service_type') or 'search_url'),
    )
    _log_event('order_completed', order_id=oid, lot_id=od.get('lot_id'), service=od.get('service_type'), qty=od.get('qty'), cost_rub=round(float(cost_rub or 0.0), 2), buyer=od.get('buyer'))
    lid_done = str(od.get('lot_id') or '')
    _apply_after_sale_action(lid_done, oid, int(od.get('qty') or 1))
    if lid_done:
        with _bindings_lock:
            b_after = _bindings.get(lid_done)
            b_after = _normalize_binding(b_after) if isinstance(b_after, dict) else None
        if b_after and b_after.get('fp_amount_mode') in ('by_stock', 'fixed'):
            threading.Thread(target=_sync_lot_fp_amount, args=(lid_done, b_after), daemon=True).start()
    _request_stock_check()
    bal_txt = ''
    if str(od.get('service_type') or '') != 'database':
        try:
            prof = _refresh_profile()
            bal_txt = f"\n💰 Баланс LZT Market: {_fmt_rub(prof.get('balance'))}"
        except Exception:
            pass
    warn = ''
    price_rub = float(od.get('price_rub') or 0.0)
    if od.get('currency') in ('', 'rub', '₽') and price_rub > 0 and cost_rub > 0 and price_rub < cost_rub:
        warn = f'\n⚠️ <b>Продано дешевле закупки!</b> ({price_rub:.2f} ₽ &lt; {cost_rub:.2f} ₽)'
    _notify_admin(
        f"✅ <b>Заказ #{_esc(oid)} выдан</b>\n"
        f"{_service_icon(od.get('service_type'))} {_esc(od.get('product_title'))} ×{od.get('qty')}\n"
        f"👤 {_esc(od.get('buyer'))}\n"
        f"💵 Продажа: {price_rub:.2f} {od.get('currency') or '₽'} | Закупка: {_fmt_rub(cost_rub)}"
        + (f'\nℹ️ {_esc(extra_info)}' if extra_info else '')
        + f'{bal_txt}{warn}',
        etype='success',
    )


def _remember_purchased_item(meta: Dict[str, Any], oid: str, chat_id: Any, buyer: str) -> None:
    iid = int(meta.get('item_id') or 0)
    if iid <= 0:
        return
    with _purchased_lock:
        _purchased[str(iid)] = {
            'item_id': iid,
            'order_id': str(oid),
            'chat_id': chat_id,
            'buyer': str(buyer or ''),
            'category_id': str(meta.get('category_id') or ''),
            'title': str(meta.get('title') or 'Аккаунт'),
            'login': str(meta.get('login') or '').strip(),
            'email': str(meta.get('email') or '').strip(),
            'email_password': str(meta.get('email_password') or '').strip(),
            'email_provider': str(meta.get('email_provider') or '').strip().lower(),
            'email_login_url': str(meta.get('email_login_url') or '').strip(),
            'has_mafile': bool(meta.get('has_mafile')),
            'meta_v': int(meta.get('meta_v') or 2),
            'created_at': _now_str(),
        }
        _save_purchased()


def _fulfill_order(oid: str, od: Dict[str, Any]) -> None:
    stype = str(od.get('service_type') or 'search_url')
    binding = dict(od.get('binding') or {})
    qty = max(1, int(od.get('qty') or 1))
    price_rub = float(od.get('price_rub') or 0.0)
    currency = str(od.get('currency') or '')
    lot_id = str(od.get('lot_id') or '')

    if stype == 'database':
        db_id = str(binding.get('database_id') or '')
        values = _reserve_database_items(db_id, oid, qty)
        with _orders_lock:
            if oid in _pending:
                _pending[oid]['step'] = 'sending'
                _save_orders_state()
        delivery = _send_goods(oid, od['chat_id'], od['buyer'], values, od['product_title'], len(values), lot_id=lot_id)
        if not delivery.get('goods_sent'):
            with _orders_lock:
                if oid in _pending:
                    _pending[oid]['delivery_uncertain'] = True
                    _save_orders_state()
            _manual_check(oid, 'FunPay не подтвердил отправку аккаунтов из локальной базы. Резерв сохранён.')
            return
        _commit_database_reservation(db_id, oid)
        _complete_order_success(oid, 0.0, extra_info=f'База аккаунтов ({len(values)} шт.)')
        _log_event('db_delivery_ok', order_id=oid, db_id=db_id, qty=len(values))
        return

    client = _get_client()
    if not client:
        raise LZTApiError('NO_API_KEY', 'API-токен LZT Market не задан', 401)

    prof = _refresh_profile()
    balance_avail = float(prof.get('balance') or 0.0)

    candidates: List[Dict[str, Any]] = []
    if stype == 'item_id':
        if qty > 1:
            raise LZTApiError('OUT_OF_STOCK', f'По этому лоту доступен только 1 аккаунт, запрошено {qty} шт.', 404)
        iid = int(binding.get('item_id') or 0)
        if iid <= 0:
            raise LZTApiError('ITEM_NOT_FOUND', 'Не указан item_id товара LZT Market', 404)
        it = client.get_item(iid)
        state = str(it.get('item_state') or 'active').lower()
        if state in ('closed', 'deleted', 'sold', 'paid') or it.get('buyer_user_id'):
            raise LZTApiError('ITEM_NOT_FOUND', f'Товар LZT #{iid} уже продан или закрыт', 404)
        candidates = [it]
    else:
        candidates = _search_candidates_for_binding(binding, max_age=0.0, min_items=qty)
        if not candidates:
            raise LZTApiError('OUT_OF_STOCK', 'По фильтрам LZT Market не найдено подходящих аккаунтов', 404)

    max_price = float(binding.get('max_price') or 0.0)
    if max_price > 0:
        candidates = [c for c in candidates if _parse_price(c.get('price')) <= max_price + 1e-6]
    if len(candidates) < qty:
        raise LZTApiError('OUT_OF_STOCK', f'Найдено {len(candidates)} подходящих аккаунтов, нужно {qty}', 404)

    est_total = sum(_parse_price(c.get('price')) for c in candidates[:qty])
    _check_loss_protection(price_rub, currency, est_total)
    if est_total > 0 and balance_avail + 1e-6 < est_total:
        raise LZTApiError('INSUFFICIENT_BALANCE', f'На балансе {balance_avail:.2f} ₽, а нужно минимум {est_total:.2f} ₽ для {qty} шт.', 402)

    delivered_blocks: List[str] = []
    bought_ids: List[int] = []
    bought_metas: List[Dict[str, Any]] = []
    total_cost = 0.0
    last_err: Optional[Exception] = None

    prev_buying_id = int(od.get('buying_item_id') or 0)
    if prev_buying_id > 0:
        owned_prev = client.check_owned_item(prev_buying_id, retries=1, delay=0.0)
        if owned_prev is not None:
            owned_prev = _enrich_lzt_item_email(client, owned_prev, prev_buying_id)
            lines, meta = _format_lzt_credentials(owned_prev)
            actual_p = _parse_price(owned_prev.get('price'))
            total_cost += actual_p
            bought_ids.append(prev_buying_id)
            bought_metas.append(meta)
            _log_event('lzt_fast_buy_reused_owned', order_id=oid, item_id=prev_buying_id)
            if qty > 1:
                delivered_blocks.append(_format_lzt_compact_line(meta, lines))
            else:
                delivered_blocks.extend(lines)

    for cand in candidates:
        if len(delivered_blocks) >= qty:
            break
        iid = int(cand.get('item_id') or 0)
        if iid <= 0 or iid in bought_ids:
            continue
        item_price = _parse_price(cand.get('price'))
        if max_price > 0 and item_price > max_price + 1e-6:
            continue
        if cfg_get('loss_protection') and currency in ('', 'rub', '₽') and price_rub > 0:
            min_margin = max(0.0, float(cfg_get('loss_min_margin_percent') or 0.0))
            if (total_cost + item_price) * (1.0 + min_margin / 100.0) > price_rub:
                last_err = LZTApiError('LOSS_BLOCK', f'Цена кандидата {item_price:.2f} ₽ нарушает защиту от убытка', 400)
                continue
        with _orders_lock:
            if oid in _pending:
                _pending[oid]['buying_item_id'] = iid
                _save_orders_state()
        try:
            buy_res = client.fast_buy(iid, price=item_price if item_price > 0 else None, balance_id=_active_buy_balance_id(item_price))
            item_obj = buy_res.get('item') if isinstance(buy_res.get('item'), dict) else buy_res
            item_obj = _enrich_lzt_item_email(client, item_obj, iid)
            lines, meta = _format_lzt_credentials(item_obj)
            actual_p = _parse_price(item_obj.get('price', item_price))
            total_cost += actual_p
            bought_ids.append(iid)
            bought_metas.append(meta)
            _log_event('lzt_fast_buy_ok', order_id=oid, item_id=iid, price_rub=round(actual_p, 2))
            if qty > 1:
                delivered_blocks.append(_format_lzt_compact_line(meta, lines))
            else:
                delivered_blocks.extend(lines)
        except LZTApiError as e:
            last_err = e
            _log_event('lzt_fast_buy_err', level=logging.WARNING, order_id=oid, item_id=iid, code=e.code, error=e.message)
            if e.code in ('INSUFFICIENT_BALANCE', 'UNAUTHORIZED', 'FORBIDDEN'):
                if not delivered_blocks:
                    raise
                break
            continue
        except Exception as e:
            last_err = e
            continue

    if not delivered_blocks:
        if isinstance(last_err, LZTApiError):
            raise last_err
        raise LZTApiError('BUY_FAILED', str(last_err or 'Не удалось купить подходящий аккаунт на LZT Market'), 400)

    with _orders_lock:
        if oid in _pending:
            _pending[oid]['lzt_item_ids'] = bought_ids
            _pending[oid]['cost_rub'] = round(total_cost, 2)
            _pending[oid]['step'] = 'sending'
            _save_orders_state()

    for meta in bought_metas:
        _remember_purchased_item(meta, oid, od['chat_id'], od['buyer'])

    delivery = _send_goods(oid, od['chat_id'], od['buyer'], delivered_blocks, od['product_title'], len(bought_ids), lot_id=lot_id)
    if not delivery.get('goods_sent'):
        with _orders_lock:
            if oid in _pending:
                _pending[oid]['delivery_uncertain'] = True
                _save_orders_state()
        _manual_check(oid, f'Аккаунты LZT ({bought_ids}) куплены, но FunPay не подтвердил отправку. Проверьте вручную!')
        return

    if len(bought_ids) < qty:
        _fp_send(od['chat_id'], f'⚠️ Удалось выдать {len(bought_ids)} из {qty} шт. Продавец уведомлён.', od['buyer'])
        _notify_admin(f'⚠️ <b>Частичная выдача #{_esc(oid)}</b>: выдано {len(bought_ids)}/{qty} (LZT: {bought_ids})', etype='failure')

    _complete_order_success(oid, total_cost, extra_info=f'LZT ID: {", ".join(str(x) for x in bought_ids)}')


def _process_order_work(oid: str) -> None:
    with _orders_lock:
        od = _pending.get(oid)
        if not od:
            return
        od = dict(od)
        _pending[oid]['step'] = 'processing'
        _save_orders_state()

    try:
        _fulfill_order(oid, od)
    except LZTNetworkError as e:
        _manual_check(oid, str(e))
    except LZTApiError as e:
        _fail_order(oid, e)
    except Exception as e:
        logger.exception(f'{LP} #{oid} неожиданная ошибка выполнения: {e}')
        _notify_admin(f'⚠️ <b>Ошибка плагина в заказе #{_esc(oid)}</b>\n{_esc(str(e)[:300])}', etype='error')
        _manual_check(oid, str(e))


def process_order(oid: str, manual: bool = False) -> None:
    with _orders_lock:
        od = _pending.get(oid)
        if not od or oid in _active_workers or oid in _processed or od.get('delivery_uncertain'):
            return
        if _order_error_hold(od):
            if not manual:
                return
            od['error_hold'] = False
            od['error'] = ''
            od['step'] = 'processing'
            _save_orders_state()
        _active_workers.add(oid)
    try:
        _process_order_work(oid)
    except Exception as e:
        logger.exception(f'{LP} #{oid} ошибка process_order: {e}')
        _manual_check(oid, str(e))
    finally:
        with _orders_lock:
            _active_workers.discard(oid)


def _message_chat_id(event: Any, msg: Any = None):
    for obj in (msg, event):
        if obj is None:
            continue
        for attr in ('chat_id', 'chatId'):
            cid = _normalize_chat_id(getattr(obj, attr, None))
            if cid is not None:
                return cid
        chat = getattr(obj, 'chat', None)
        cid = _normalize_chat_id(getattr(chat, 'id', None))
        if cid is not None:
            return cid
    return None


def _is_own_message(msg: Any) -> bool:
    if cardinal is None or msg is None:
        return False
    try:
        my_id = getattr(cardinal.account, 'id', None)
        author_id = getattr(msg, 'author_id', None)
        if my_id is not None and author_id is not None and int(my_id) == int(author_id):
            return True
        my_name = str(getattr(cardinal.account, 'username', '') or '').strip().lower()
        author = str(getattr(msg, 'author', '') or '').strip().lower()
        if my_name and author and my_name == author:
            return True
        if getattr(msg, 'by_bot', False):
            return True
    except Exception:
        pass
    return False


def _cmd_dedup_claim(kind: str, chat_id: Any, text: str) -> bool:
    key = f'{kind}:{chat_id}:{text.strip().lower()}'
    now = time.time()
    with _cmd_dedup_lock:
        for k in [x for x, ts in list(_cmd_dedup_seen.items()) if now - ts > 10.0]:
            _cmd_dedup_seen.pop(k, None)
        if key in _cmd_dedup_seen:
            return False
        _cmd_dedup_seen[key] = now
        return True


def _find_buyer_purchased(chat_id: Any, buyer_username: Optional[str] = None) -> List[Dict[str, Any]]:
    cid_s = str(chat_id) if chat_id is not None else ''
    b_low = str(buyer_username or '').strip().lower()
    res = []
    with _purchased_lock:
        for r in _purchased.values():
            if not isinstance(r, dict):
                continue
            if cid_s and str(r.get('chat_id') or '') == cid_s:
                res.append(dict(r))
            elif b_low and str(r.get('buyer') or '').strip().lower() == b_low:
                res.append(dict(r))
    res.sort(key=lambda x: str(x.get('created_at') or ''), reverse=True)
    return res


def _format_mail_timestamp(raw_ts: Any) -> str:
    if raw_ts in (None, ''):
        return ''
    ts_val: Optional[float] = None
    if isinstance(raw_ts, (int, float)):
        ts_val = float(raw_ts)
    else:
        s = str(raw_ts).strip()
        if s.isdigit():
            ts_val = float(s)
        else:
            try:
                dt = datetime.fromisoformat(s.replace('Z', '+00:00'))
                ts_val = dt.timestamp()
            except Exception:
                return s[:40]
    if ts_val is None or ts_val <= 0:
        return ''
    if ts_val > 1e12:
        ts_val = ts_val / 1000.0
    try:
        dt_loc = datetime.fromtimestamp(ts_val)
        now_ts = time.time()
        diff = max(0, int(now_ts - ts_val))
        if diff < 60:
            ago = f'{diff} сек. назад'
        elif diff < 3600:
            ago = f'{diff // 60} мин. назад'
        elif diff < 86400:
            ago = f'{diff // 3600} ч. назад'
        else:
            ago = f'{diff // 86400} дн. назад'
        if dt_loc.date() == datetime.now().date():
            return f"{dt_loc.strftime('%H:%M:%S')} ({ago})"
        return f"{dt_loc.strftime('%d.%m.%Y %H:%M:%S')} ({ago})"
    except Exception:
        return ''


def _html_to_plain_lines(raw_html: str) -> str:
    txt = str(raw_html or '')
    if not txt:
        return ''
    txt = re.sub(r'<(?:style|script|head)[^>]*>.*?</(?:style|script|head)>', '\n', txt, flags=re.IGNORECASE | re.DOTALL)
    txt = re.sub(r'<br\s*/?>|</(?:p|div|tr|td|th|h[1-6]|li)>', '\n', txt, flags=re.IGNORECASE)
    txt = re.sub(r'<[^>]+>', ' ', txt)
    txt = html.unescape(txt)
    lines = [re.sub(r'[ \t]+', ' ', ln).strip() for ln in txt.splitlines()]
    return '\n'.join(ln for ln in lines if ln)


def _infer_mail_purpose(subject: str, sender: str = '', text: str = '') -> str:
    comb = f'{subject} {text[:300]}'.lower()
    if any(w in comb for w in ('access from new', 'steam guard', 'login', 'sign in', 'вход в аккаунт', 'нового устройства')):
        return 'Вход в аккаунт (Steam Guard)' if 'steam' in comb or 'steampowered' in sender.lower() else 'Вход в аккаунт'
    if any(w in comb for w in ('verify your email', 'confirm your email', 'email address', 'подтверждение почты', 'подтвердите адрес')):
        return 'Подтверждение почты'
    if any(w in comb for w in ('password', 'парол', 'reset')):
        return 'Смена / сброс пароля'
    if any(w in comb for w in ('phone', 'телефон', 'sms')):
        return 'Привязка / смена телефона'
    if any(w in comb for w in ('recover', 'восстановлен')):
        return 'Восстановление аккаунта'
    if any(w in comb for w in ('trade', 'обмен', 'market', 'торгов')):
        return 'Подтверждение обмена / площадки'
    return subject or 'Подтверждение действия'


def _extract_code_from_plain_text(plain: str) -> str:
    text = str(plain or '')
    if not text.strip():
        return ''
    skip_words = {
        'STEAM', 'VALVE', 'HTTPS', 'EMAIL', 'LOGIN', 'HELLO', 'THANK', 'GUARD',
        'CLICK', 'CHECK', 'RESET', 'PHONE', 'CHEER', 'TITLE', 'STYLE', 'WIDTH',
        'TABLE', 'COLOR', 'ARIAL', 'SANS', 'MEDIA', 'BLOCK', 'SOLID', 'RIGHT',
    }
    for pat in (
        r'(?:access\s*code|verification\s*code|security\s*code|confirmation\s*code|steam\s*guard\s*code|your\s*code|код\s*подтверждения|код\s*доступа|ваш\s*код)[^\n:]{0,30}[:\s]+([A-Z0-9]{4,8})\b',
        r'(?m)^\s*([A-Z0-9]{5})\s*$',
        r'(?m)^\s*(\d{4,8})\s*$',
    ):
        for m in re.finditer(pat, text, re.IGNORECASE):
            cand = m.group(1).strip()
            if cand.upper() in skip_words:
                continue
            if any(ch.isdigit() for ch in cand) or (len(cand) == 5 and cand.isupper() and cand.isalnum()):
                return cand
    return ''


def _extract_html_title(raw_html: str) -> str:
    m = re.search(r'<title[^>]*>(.*?)</title>', str(raw_html or ''), re.IGNORECASE | re.DOTALL)
    if not m:
        return ''
    return re.sub(r'\s+', ' ', html.unescape(m.group(1))).strip()[:120]


def _extract_code_and_meta_from_lzt_response(data: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {'code': '', 'date': '', 'subject': '', 'sender': '', 'ttl_sec': 0, 'last_letter': ''}
    if not isinstance(data, dict):
        return out

    sys_time = 0.0
    if isinstance(data.get('system_info'), dict):
        try:
            sys_time = float(data['system_info'].get('time') or 0)
        except Exception:
            sys_time = 0.0

    containers = []
    for box_key in ('codeData', 'code_data', 'data', 'email', 'letter'):
        if isinstance(data.get(box_key), dict):
            containers.append(data[box_key])
    containers.append(data)

    for box in containers:
        if not out['code']:
            for k in ('code', 'guard_code', 'steam_guard_code', 'mafile_code', 'email_code', 'confirm_code', 'confirmation_code', 'login_code', 'value'):
                v = box.get(k)
                if v not in (None, '') and not isinstance(v, (dict, list)):
                    out['code'] = str(v).strip()
                    break
        if not out['date']:
            for dk in ('date', 'timestamp', 'date_timestamp', 'created_at', 'email_date', 'received_at', 'time'):
                dv = box.get(dk)
                if dv not in (None, ''):
                    try:
                        num_d = float(dv)
                        ref_now = sys_time if sys_time > 0 else time.time()
                        if 0 < (num_d - ref_now) <= 60:
                            out['ttl_sec'] = int(num_d - ref_now)
                    except Exception:
                        pass
                    out['date'] = _format_mail_timestamp(dv)
                    if out['date']:
                        break
        if not out['subject']:
            for sk in ('subject', 'title', 'email_subject'):
                sv = box.get(sk)
                if sv not in (None, ''):
                    out['subject'] = str(sv).strip()[:120]
                    break
        if not out['sender']:
            sv = box.get('from') or box.get('sender')
            if sv not in (None, ''):
                out['sender'] = str(sv).strip()[:80]

    if not out['code'] and isinstance(data.get('codes'), list) and data['codes']:
        first = data['codes'][0]
        if isinstance(first, dict):
            out['code'] = str(first.get('code') or first.get('value') or '').strip()
            if not out['date']:
                out['date'] = _format_mail_timestamp(first.get('date') or first.get('timestamp') or first.get('created_at'))
            if not out['subject']:
                out['subject'] = str(first.get('subject') or first.get('title') or '').strip()[:120]
        else:
            out['code'] = str(first).strip()

    letters = data.get('letters')
    if not isinstance(letters, list) and isinstance(data.get('data'), dict):
        letters = data['data'].get('letters')
    if isinstance(letters, list) and letters:
        ordered = sorted(
            [r for r in letters if isinstance(r, dict)],
            key=lambda r: float(r.get('date') or r.get('timestamp') or 0) if str(r.get('date') or r.get('timestamp') or '').replace('.', '', 1).isdigit() else 0.0,
            reverse=True,
        )
        for idx, row in enumerate(ordered[:10]):
            plain = str(row.get('textPlain') or row.get('body') or row.get('text') or '').strip()
            raw_html = str(row.get('textHtml') or row.get('html') or '')
            subj = str(row.get('subject') or row.get('title') or _extract_html_title(raw_html) or '').strip()[:120]
            sender = str(row.get('from') or row.get('sender') or '').strip()[:80]
            dt_s = _format_mail_timestamp(row.get('date') or row.get('timestamp') or row.get('created_at') or row.get('received_at'))
            if idx == 0:
                if subj and not out['subject']:
                    out['subject'] = subj
                if sender and not out['sender']:
                    out['sender'] = sender
                if dt_s and not out['date']:
                    out['date'] = dt_s
                summary_parts = [p for p in (subj, f'от {sender}' if sender else '', dt_s) if p]
                out['last_letter'] = ' | '.join(summary_parts)
            if not out['code']:
                found_code = _extract_code_from_plain_text(plain)
                if not found_code and raw_html:
                    found_code = _extract_code_from_plain_text(_html_to_plain_lines(raw_html))
                if found_code:
                    out['code'] = found_code
                    out['subject'] = subj or out['subject']
                    out['sender'] = sender or out['sender']
                    out['date'] = dt_s or out['date']
                    out['purpose'] = _infer_mail_purpose(out['subject'], out['sender'], plain)
                    break
    if out['code'] and not out.get('purpose'):
        out['purpose'] = _infer_mail_purpose(out.get('subject', ''), out.get('sender', ''))
    return out


def _extract_code_from_lzt_response(data: Any) -> str:
    return str(_extract_code_and_meta_from_lzt_response(data).get('code') or '')


def _fetch_email_code_and_meta_for_item(client: LZTClient, target: Dict[str, Any], iid: int) -> Dict[str, Any]:
    try:
        res = _extract_code_and_meta_from_lzt_response(client.get_email_code(iid))
        if res['code']:
            return res
    except Exception:
        pass
    email = str(target.get('email') or '').strip()
    epass = str(target.get('email_password') or '').strip()
    if not epass:
        try:
            te = client.get_temp_email_password(iid)
            if isinstance(te, dict):
                email = email or str(te.get('email') or te.get('temp_email') or '').strip()
                epass = str(te.get('password') or te.get('temp_email_password') or te.get('email_password') or '').strip()
        except Exception:
            pass
    if email and epass:
        try:
            return _extract_code_and_meta_from_lzt_response(client.get_letters2(email, epass, limit=10))
        except Exception:
            pass
    return {'code': '', 'date': '', 'subject': '', 'sender': '', 'ttl_sec': 0, 'last_letter': ''}


def _fetch_email_code_for_item(client: LZTClient, target: Dict[str, Any], iid: int) -> str:
    return str(_fetch_email_code_and_meta_for_item(client, target, iid).get('code') or '')


def _match_buyer_item(items: List[Dict[str, Any]], arg: Optional[str]) -> Optional[Dict[str, Any]]:
    if not items:
        return None
    if not arg:
        return items[0] if len(items) == 1 else None
    needle = str(arg).strip().lstrip('#').lower()
    for it in items:
        for field in ('order_id', 'login', 'email', 'item_id'):
            val = str(it.get(field) or '').strip().lstrip('#').lower()
            if val and val == needle:
                return it
    for it in items:
        for field in ('login', 'email', 'order_id'):
            val = str(it.get(field) or '').strip().lower()
            if val and needle in val:
                return it
    return None


def _ensure_purchased_item_meta(target: Dict[str, Any]) -> Dict[str, Any]:
    iid = int(target.get('item_id') or 0)
    if iid <= 0 or (int(target.get('meta_v') or 0) >= 2 and target.get('meta_checked')):
        return target
    client = _get_client()
    if not client:
        return target
    try:
        it = client.get_item(iid)
        url = _extract_email_login_url(it) or str(target.get('email_login_url') or '')
        ed = it.get('emailLoginData') or it.get('email_login_data')
        prov = str(it.get('email_provider') or (ed.get('provider') if isinstance(ed, dict) else '') or target.get('email_provider') or '').strip().lower()
        has_mf = _item_has_sda(it)
        login_val = str(target.get('login') or it.get('login') or (it.get('loginData', {}).get('login') if isinstance(it.get('loginData'), dict) else '') or '').strip()
        email_val = str(target.get('email') or (ed.get('login') if isinstance(ed, dict) else '') or it.get('temp_email') or '').strip()
        epass_val = str(target.get('email_password') or (ed.get('password') if isinstance(ed, dict) else '') or it.get('temp_email_password') or '').strip()
        target = dict(target)
        target['login'] = login_val
        target['email'] = email_val
        target['email_password'] = epass_val
        target['email_login_url'] = url
        target['email_provider'] = prov
        target['has_mafile'] = has_mf
        target['meta_v'] = 2
        target['meta_checked'] = True
        with _purchased_lock:
            if str(iid) in _purchased:
                _purchased[str(iid)].update({
                    'login': login_val,
                    'email': email_val,
                    'email_password': epass_val,
                    'email_login_url': url,
                    'email_provider': prov,
                    'has_mafile': has_mf,
                    'meta_v': 2,
                    'meta_checked': True,
                })
                _save_purchased()
    except Exception:
        pass
    return target


def _build_buyer_info_message(items: List[Dict[str, Any]]) -> str:
    lines = ['ℹ️ Информация по заказу:' if len(items) == 1 else 'ℹ️ Информация и команды для ваших аккаунтов:', '']
    for raw_it in items[:5]:
        it = _ensure_purchased_item_meta(raw_it)
        login = str(it.get('login') or '').strip()
        email = str(it.get('email') or '').strip()
        oid = str(it.get('order_id') or '').strip()
        has_sda = bool(it.get('has_mafile'))
        key_acc = login or oid
        key_mail = email or login or oid
        svc_name, svc_url = _detect_email_service(email, str(it.get('email_provider') or ''), str(it.get('email_login_url') or ''))

        if oid:
            lines.append(f'📦 Заказ: #{oid}')
        if login:
            lines.append(f'🎮 Аккаунт: {login}')
        if email:
            lines.append(f'📧 Почта: {email}')
            lines.append(f'🌐 Почтовый сервис: {svc_name}' + (f' ({svc_url})' if svc_url else ''))
        if has_sda:
            lines.append(f'🔐 Код Steam Guard (SDA): !код_{key_acc}')
            lines.append(f'🔓 Отвязать Steam Guard (SDA): !отвязать_{key_acc}')
        lines.append(f'📩 Код с почты: !почта_{key_mail}')
        lines.append('')
    return '\n'.join(lines).strip()


def _format_mail_code_message(email_label: str, meta: Dict[str, Any]) -> str:
    sender = str(meta.get('sender') or email_label or '-').strip()
    dt_s = str(meta.get('date') or 'только что').strip()
    code = str(meta.get('code') or '').strip()
    purpose = str(meta.get('purpose') or meta.get('subject') or 'Подтверждение действия').strip()
    return (
        f'Письмо от: {sender}\n'
        f'Дата: {dt_s}\n'
        f'Код: {code}\n'
        f'Для чего: {purpose}'
    )


def _execute_buyer_code_command(chat_id: Any, buyer: str, m_info, m_code, m_mail, m_unsda) -> None:
    items = _find_buyer_purchased(chat_id, buyer)
    if not items:
        _fp_send(chat_id, 'ℹ️ В этом чате нет купленных аккаунтов с привязкой к кодам.', buyer)
        return

    if m_info:
        arg_i = m_info.group(1)
        if arg_i:
            needle = str(arg_i).strip().lstrip('#').lower()
            by_order = [it for it in items if str(it.get('order_id') or '').strip().lstrip('#').lower() == needle]
            if by_order:
                _log_event('buyer_info_cmd', buyer=buyer, order_id=by_order[0].get('order_id'), count=len(by_order))
                _fp_send(chat_id, _build_buyer_info_message(by_order), buyer)
                return
            matched = _match_buyer_item(items, arg_i)
            if not matched:
                _fp_send(chat_id, f'⚠️ Заказ или аккаунт «{arg_i}» не найден в этом чате.', buyer)
                return
            _log_event('buyer_info_cmd', buyer=buyer, order_id=matched.get('order_id'))
            _fp_send(chat_id, _build_buyer_info_message([matched]), buyer)
            return
        if len(items) > 1:
            seen_oids = []
            for it in items:
                oid_s = str(it.get('order_id') or '').strip()
                if oid_s and oid_s not in seen_oids:
                    seen_oids.append(oid_s)
            cmd_list = '\n'.join(f'• !инфо_{o}' for o in seen_oids[:10])
            _log_event('buyer_info_cmd', buyer=buyer, count=len(seen_oids))
            _fp_send(chat_id, f'ℹ️ У вас несколько заказов. Выберите нужный:\n{cmd_list}', buyer)
            return
        _log_event('buyer_info_cmd', buyer=buyer, order_id=items[0].get('order_id'))
        _fp_send(chat_id, _build_buyer_info_message([items[0]]), buyer)
        return

    client = _get_client()
    if not client:
        _fp_send(chat_id, '⚠️ Сервис временно недоступен, обратитесь к продавцу.', buyer)
        return

    arg = (m_code or m_mail or m_unsda).group(1)
    target = _match_buyer_item(items, arg)
    if target is None:
        if arg:
            _fp_send(chat_id, '⚠️ Аккаунт по указанным данным не найден. Напишите !инфо_НОМЕРЗАКАЗА, чтобы увидеть точные команды.', buyer)
        else:
            _fp_send(chat_id, 'ℹ️ У вас несколько купленных аккаунтов. Напишите !инфо, чтобы выбрать нужный заказ.', buyer)
        return

    target = _ensure_purchased_item_meta(target)
    iid = int(target.get('item_id') or 0)
    acc_label = str(target.get('login') or target.get('email') or target.get('order_id') or '')
    has_sda = bool(target.get('has_mafile'))

    try:
        if m_unsda:
            if not has_sda:
                _fp_send(chat_id, f'ℹ️ К аккаунту {acc_label} Steam Guard (SDA) не привязан.', buyer)
                return
            client.remove_mafile(iid)
            with _purchased_lock:
                if str(iid) in _purchased:
                    _purchased[str(iid)]['has_mafile'] = False
                    _purchased[str(iid)]['sda_removed'] = True
                    _save_purchased()
            _log_event('buyer_unsda_cmd', buyer=buyer, item_id=iid, ok=True)
            _fp_send(chat_id, f'✅ Steam Guard (SDA) отвязан от аккаунта {acc_label}.'.strip(), buyer)
            return

        if m_mail:
            meta_m = _fetch_email_code_and_meta_for_item(client, target, iid)
            _log_event('buyer_code_cmd', buyer=buyer, item_id=iid, cmd='mail', ok=bool(meta_m['code']))
            if meta_m['code']:
                _fp_send_goods_without_marker(chat_id, _format_mail_code_message(str(target.get('email') or acc_label), meta_m), buyer)
            elif meta_m.get('last_letter'):
                _fp_send(
                    chat_id,
                    f"⏳ Нового кода подтверждения на почте пока нет.\nПоследнее письмо: {meta_m['last_letter']}\nЗапросите код ещё раз и повторите команду через 15 секунд.",
                    buyer,
                )
            else:
                _fp_send(chat_id, '⏳ Письмо или код с почты пока не найдены. Попробуйте через 15-30 секунд.', buyer)
            return

        if has_sda:
            g_res = client.get_guard_code(iid)
            g_meta = _extract_code_and_meta_from_lzt_response(g_res)
            guard_code = str(g_meta.get('code') or '')
            if guard_code:
                ttl = int(g_meta.get('ttl_sec') or 0)
                ttl_txt = f'актуален ещё ~{ttl} сек.' if ttl > 0 else 'актуален ~30 сек.'
                _log_event('buyer_code_cmd', buyer=buyer, item_id=iid, cmd='code', source='guard', ok=True)
                _fp_send(chat_id, f'🔐 Steam Guard (SDA) для {acc_label} ({ttl_txt}):', buyer)
                _fp_send_goods_without_marker(chat_id, guard_code, buyer)
                return
            _log_event('guard_code_empty_resp', item_id=iid, keys=','.join(list(g_res.keys())[:10]) if isinstance(g_res, dict) else '')

        meta_m = _fetch_email_code_and_meta_for_item(client, target, iid)
        _log_event('buyer_code_cmd', buyer=buyer, item_id=iid, cmd='code', source='email' if meta_m['code'] else 'none', ok=bool(meta_m['code']))
        if meta_m['code']:
            _fp_send_goods_without_marker(chat_id, _format_mail_code_message(str(target.get('email') or acc_label), meta_m), buyer)
        elif meta_m.get('last_letter'):
            _fp_send(
                chat_id,
                f"⏳ Нового кода подтверждения на почте пока нет.\nПоследнее письмо: {meta_m['last_letter']}",
                buyer,
            )
        else:
            _fp_send(chat_id, '⏳ Нового кода подтверждения пока нет. Запросите код и повторите через 15 секунд.', buyer)
    except Exception as e:
        err_clean = _sanitize_buyer_text(_error_human(e)) or 'внутренняя ошибка'
        _log_event('buyer_code_cmd_error', level=logging.WARNING, buyer=buyer, item_id=iid, error=_error_human(e))
        _fp_send(chat_id, f'⚠️ Не удалось выполнить запрос: {err_clean}', buyer)


def _handle_buyer_code_command(event: Any, msg: Any, text: str) -> bool:
    if not cfg_get('buyer_code_commands_enabled') or _is_own_message(msg):
        return False
    clean = _clean_text(text)
    m_info = INFO_COMMAND_RE.fullmatch(clean)
    m_code = CODE_COMMAND_RE.fullmatch(clean)
    m_mail = MAIL_COMMAND_RE.fullmatch(clean)
    m_unsda = UNSDA_COMMAND_RE.fullmatch(clean)
    if not m_info and not m_code and not m_mail and not m_unsda:
        return False

    chat_id = _message_chat_id(event, msg)
    buyer = str(getattr(msg, 'author', '') or '').strip()
    if not buyer or buyer.lower() == 'funpay' or getattr(msg, 'author_id', None) == 0:
        return False
    if not _cmd_dedup_claim('lzt_code', chat_id, clean):
        return True

    threading.Thread(
        target=_execute_buyer_code_command,
        args=(chat_id, buyer, m_info, m_code, m_mail, m_unsda),
        daemon=True,
    ).start()
    return True


def _handle_stock_command(event: Any, msg: Any, text: str) -> bool:
    if not cfg_get('buyer_stock_command_enabled') or _is_own_message(msg):
        return False
    clean = _clean_text(text)
    m_lot = STOCK_COMMAND_RE.fullmatch(clean)
    m_help = STOCK_COMMAND_HELP_RE.fullmatch(clean)
    if not m_lot and not m_help:
        return False
    chat_id = _message_chat_id(event, msg)
    buyer = str(getattr(msg, 'author', '') or '')
    if not _cmd_dedup_claim('stock', chat_id, clean):
        return True
    if m_help:
        _fp_send(chat_id, '📦 Чтобы проверить наличие товара, отправьте: !сток_IDЛОТА (например, !сток_12345678)', buyer)
        return True
    lot_id = m_lot.group(1)
    with _bindings_lock:
        b = _bindings.get(str(lot_id))
    if not b:
        return False
    b = _normalize_binding(b)
    ok, stock, _ = _binding_source_stock(b, max_age=30.0)
    _log_event('buyer_stock_cmd', buyer=buyer, lot_id=lot_id, stock=stock, ok=ok)
    st_txt = f'в наличии {stock} шт. ✅' if ok else f'нет в наличии ({stock or 0} шт.) ❌'
    safe_title = _sanitize_buyer_text(b.get('lot_name') or b.get('product_title') or 'Аккаунт') or 'Аккаунт'
    _fp_send(chat_id, f'📦 Лот #{lot_id} ({safe_title}): {st_txt}', buyer)
    return True


def _handle_new_order_work(cardinal_obj, event, *args) -> None:
    global cardinal
    if cardinal is None:
        cardinal = cardinal_obj
    if not cfg_get('plugin_enabled'):
        return
    order = getattr(event, 'order', None) or event
    oid = str(getattr(order, 'id', '') or '')
    if not oid:
        return
    raw_status = getattr(order, 'status', None)
    status_txt = str(getattr(raw_status, 'name', None) or getattr(raw_status, 'value', None) or raw_status or '')
    if status_txt and status_txt.upper().split('.')[-1] != 'PAID':
        return
    with _orders_lock:
        if oid in _processed or oid in _pending or oid in _seen:
            return
        _seen.add(oid)

    try:
        lot_id, raw_binding, full_order = _find_binding(order, event)
        binding = _normalize_binding(raw_binding) if raw_binding else None
    except Exception as e:
        logger.error(f'{LP} #{oid} ошибка матчинга: {e}')
        lot_id, binding, full_order = (None, None, None)

    if not binding:
        with _orders_lock:
            _seen.discard(oid)
        return

    src = full_order or order
    amount = getattr(src, 'amount', None)
    if amount is None:
        amount = getattr(order, 'amount', None)
    try:
        amount = max(1, int(amount))
    except Exception:
        amount = 1

    stype = str(binding.get('service_type') or 'search_url')
    qty = max(1, int(binding.get('qty_per_unit') or 1)) * amount
    if stype == 'item_id':
        qty = amount

    buyer = str(getattr(src, 'buyer_username', None) or getattr(order, 'buyer_username', None) or getattr(order, 'buyer', '') or '')
    chat_id = _normalize_chat_id(getattr(src, 'chat_id', None) or getattr(order, 'chat_id', None))
    if not isinstance(chat_id, int) and buyer:
        try:
            ch = cardinal.account.get_chat_by_name(buyer, True)
            if ch:
                resolved_cid = _normalize_chat_id(getattr(ch, 'id', None))
                if resolved_cid is not None:
                    chat_id = resolved_cid
        except Exception:
            pass

    raw_price = None
    for candidate_obj in (order, src):
        if candidate_obj is None:
            continue
        for attr in ('price', 'sum'):
            val = getattr(candidate_obj, attr, None)
            if val is not None and _parse_price(val) > 0:
                raw_price = val
                break
        if raw_price is not None:
            break
    price_rub = _parse_price(raw_price)
    cur_obj = getattr(order, 'currency', None) or getattr(src, 'currency', None) or ''
    currency = str(getattr(cur_obj, 'name', None) or getattr(cur_obj, 'value', None) or cur_obj or '').strip().lower()
    if currency in ('1', '₽', 'rur'):
        currency = 'rub'

    raw_title = str(binding.get('lot_name') or binding.get('product_title') or 'Аккаунт')
    product_title = _sanitize_buyer_text(raw_title) or 'Аккаунт'
    max_qty = max(1, int(cfg_get('max_order_qty') or 20))
    if qty > max_qty:
        with _orders_lock:
            _seen.discard(oid)
            _pending[oid] = {
                'order_id': oid, 'lot_id': str(lot_id or ''), 'service_type': stype, 'binding': binding,
                'product_title': product_title, 'buyer': buyer, 'chat_id': chat_id,
                'amount': amount, 'qty': qty, 'price_rub': price_rub, 'currency': currency,
                'step': 'manual_check', 'error_hold': True, 'created_at': _now_str(),
            }
            _save_orders_state()
        _fail_order(oid, LZTApiError('QTY_LIMIT', f'Запрошено {qty} шт., лимит плагина: {max_qty} шт.', 400))
        return

    od = {
        'order_id': oid,
        'lot_id': str(lot_id or ''),
        'service_type': stype,
        'binding': binding,
        'product_title': product_title,
        'buyer': buyer,
        'chat_id': chat_id,
        'amount': amount,
        'qty': qty,
        'price_rub': price_rub,
        'currency': currency,
        'step': 'queued',
        'lzt_item_ids': [],
        'cost_rub': 0.0,
        'error': '',
        'error_hold': False,
        'created_at': _now_str(),
        'created_ts': time.time(),
    }
    with _orders_lock:
        _pending[oid] = od
        _seen.discard(oid)
        _save_orders_state()

    _log_event('order_accepted', order_id=oid, lot_id=lot_id, service=stype, qty=qty, buyer=buyer)
    _fp_send(chat_id, _buyer_message('payment_received', lot_id=lot_id, order_id=oid, product_title=product_title, qty=qty), buyer)
    _notify_admin(
        f"🛒 <b>Новый заказ #{_esc(oid)}</b>\n"
        f"{_service_icon(stype)} {_esc(product_title)} ×{qty}\n"
        f"👤 {_esc(buyer)} · {price_rub:.2f} {currency or '₽'}\n"
        '⚡ Запущена автовыдача...',
        etype='new_order',
    )
    threading.Thread(target=process_order, args=(oid,), daemon=True).start()


def _handle_new_message_work(cardinal_obj, event, *args) -> None:
    global cardinal
    if cardinal is None:
        cardinal = cardinal_obj
    if not cfg_get('plugin_enabled'):
        return
    msg = getattr(event, 'message', None)
    if msg is None:
        return
    text = _clean_text(str(getattr(msg, 'content', None) or getattr(msg, 'text', None) or ''))
    if not text:
        return
    if _handle_buyer_code_command(event, msg, text):
        return
    if _handle_stock_command(event, msg, text):
        return
    m = ORDER_PAID_RE.search(text)
    if m and cardinal is not None:
        oid = m.group(1)
        with _orders_lock:
            already = oid in _processed or oid in _pending or oid in _seen
        if not already:
            try:
                order = cardinal.account.get_order(oid)
                if order:
                    _handle_new_order_work(cardinal, SimpleNamespace(order=order))
            except Exception as e:
                logger.warning(f'{LP} fallback get_order({oid}): {e}')


def _balance_loop(stop: threading.Event, generation: int) -> None:
    global _low_balance_alerted
    while not stop.is_set() and generation == _runtime_generation:
        try:
            if cfg_get('plugin_enabled') and _get_client():
                prof = _refresh_profile()
                threshold = float(cfg_get('low_balance_threshold_rub') or 0.0)
                bal = float(prof.get('balance') or 0.0)
                if threshold > 0 and bal < threshold:
                    if not _low_balance_alerted:
                        _low_balance_alerted = True
                        _notify_admin(
                            f"⚠️ <b>Низкий баланс LZT Market</b>\n"
                            f"💰 Баланс: {_fmt_rub(bal)} (порог: {_fmt_rub(threshold)})\n"
                            f"⏳ Холд: {_fmt_rub(prof.get('hold'))}",
                            etype='low_balance',
                        )
                else:
                    _low_balance_alerted = False
        except Exception as e:
            logger.warning(f'{LP} balance_loop: {e}')
        interval = max(1, int(cfg_get('balance_check_interval_min') or 10)) * 60
        stop.wait(interval)


def _stock_check_once() -> None:
    if not cfg_get('plugin_enabled') or cardinal is None:
        return
    by_stock = bool(cfg_get('auto_lots_by_stock'))
    by_bal = bool(cfg_get('auto_lots_by_balance'))
    reenable = bool(cfg_get('auto_reenable_api_lots'))

    bindings = _configured_bindings()
    if not bindings:
        return

    has_client = _get_client() is not None
    bal_avail = None
    if by_bal and has_client:
        try:
            bal_avail = float(_refresh_profile().get('balance') or 0.0)
        except Exception:
            if _last_profile.get('balance') is not None:
                bal_avail = float(_last_profile['balance'])

    for lot_id, b in bindings.items():
        stype = str(b.get('service_type') or 'search_url')
        if stype != 'database' and not has_client:
            continue
        if not by_stock and not by_bal and stype != 'item_id' and b.get('fp_amount_mode') == 'off':
            continue
        should_disable = False
        reason = ''
        min_price = None
        last_stock = None

        if by_stock or stype == 'item_id' or b.get('fp_amount_mode') in ('by_stock', 'fixed'):
            try:
                ok, stock, min_price = _binding_source_stock(b, max_age=60.0)
                last_stock = stock
                if not ok:
                    if stype == 'item_id':
                        reason = f"товар LZT #{int(b.get('item_id') or 0)} продан или удалён"
                    else:
                        reason = f'нет стока ({stock})'
                    if by_stock:
                        should_disable = True
                    elif lot_id not in _oos_alerted:
                        _oos_alerted.add(lot_id)
                        _log_event('item_id_unavailable', lot_id=lot_id, item_id=b.get('item_id'), reason=reason)
                        _notify_admin(
                            f"⚠️ <b>Товар для лота #{_esc(lot_id)} пропал с LZT Market</b>\n"
                            f"📦 {_esc(b.get('product_title') or b.get('lot_name'))}\n"
                            f"Причина: {_esc(reason)}",
                            etype='out_of_stock',
                        )
                else:
                    _oos_alerted.discard(lot_id)
            except Exception:
                pass

        if not should_disable and stype != 'database' and by_bal and bal_avail is not None and min_price and min_price > 0:
            need_cost = min_price * max(1, int(b.get('qty_per_unit') or 1))
            if bal_avail + 1e-6 < need_cost:
                should_disable = True
                reason = f'недостаточно баланса ({bal_avail:.2f} ₽ < {need_cost:.2f} ₽)'

        if should_disable:
            if lot_id not in _auto_disabled:
                if _set_lot_active(lot_id, False):
                    _auto_disabled[lot_id] = {'reason': reason, 'at': _now_str()}
                    _save_auto_disabled()
                    _log_event('lot_auto_disabled', lot_id=lot_id, reason=reason)
                    if lot_id not in _oos_alerted:
                        _oos_alerted.add(lot_id)
                        _notify_admin(
                            f"🔌 <b>Лот #{_esc(lot_id)} отключён</b>\n"
                            f"📦 {_esc(b.get('product_title') or b.get('lot_name'))}\n"
                            f"Причина: {_esc(reason)}",
                            etype='out_of_stock',
                        )
        elif reenable and lot_id in _auto_disabled:
            if _set_lot_active(lot_id, True):
                _auto_disabled.pop(lot_id, None)
                _save_auto_disabled()
                _oos_alerted.discard(lot_id)
                _log_event('lot_auto_reenabled', lot_id=lot_id)
                _notify_admin(
                    f"🟢 <b>Лот #{_esc(lot_id)} снова включён</b>\n"
                    f"📦 {_esc(b.get('product_title') or b.get('lot_name'))}",
                    etype='out_of_stock',
                )
        if not should_disable and b.get('fp_amount_mode') in ('by_stock', 'fixed') and last_stock is not None:
            _sync_lot_fp_amount(lot_id, b, stock=int(last_stock or 0))


def _stock_loop(stop: threading.Event, generation: int) -> None:
    while not stop.is_set() and generation == _runtime_generation:
        try:
            _stock_check_once()
        except Exception as e:
            logger.warning(f'{LP} stock_loop: {e}')
        interval = max(30, int(cfg_get('fp_auto_sync_sec') or 90))
        _stock_wake.wait(interval)
        _stock_wake.clear()


def _recover_pending_orders_after_restart() -> None:
    time.sleep(3.0)
    with _orders_lock:
        items = list(_pending.items())
    for oid, od in items:
        if _order_error_hold(od) or od.get('delivery_uncertain'):
            continue
        if str(od.get('step') or '') == 'queued':
            threading.Thread(target=process_order, args=(oid,), daemon=True).start()


def start_background_loops(stop: threading.Event, generation: int) -> None:
    threading.Thread(target=_balance_loop, args=(stop, generation), daemon=True, name=f'lzt-bal-{generation}').start()
    threading.Thread(target=_stock_loop, args=(stop, generation), daemon=True, name=f'lzt-stock-{generation}').start()



def _onoff(flag: Any) -> str:
    return '🟢 ВКЛ' if flag else '🔴 ВЫКЛ'


def _autodeact_enabled() -> bool:
    return bool(cfg_get('auto_lots_by_stock') or cfg_get('auto_lots_by_balance'))


def _read_log_tail(max_lines: int = 30) -> str:
    path = Path(LOG_FILE)
    if not path.exists():
        return 'Лог-файл пока пуст.'
    try:
        lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
        tail = lines[-max_lines:]
        return '\n'.join(tail) if tail else 'Лог-файл пока пуст.'
    except Exception as e:
        return f'Ошибка чтения лога: {e}'


def _get_categories_cached(force: bool = False) -> List[Dict[str, Any]]:
    now = time.time()
    if not force and _categories_cache.get('items') and (now - float(_categories_cache.get('ts') or 0) < 300.0):
        return list(_categories_cache['items'])
    client = _get_client()
    if not client:
        return []
    cats = client.get_categories(top_queries=False)
    _categories_cache['ts'] = now
    _categories_cache['items'] = list(cats)
    return list(cats)


def _plugin_home(chat_id, message_id=None) -> None:
    if not tg_types:
        return
    txt = (
        f"🧩 <b>Плагин:</b> {_esc(NAME)}\n"
        f"📦 <b>Версия:</b> {_esc(VERSION)}\n"
        f"👥 <b>Автор:</b> {_esc(CREDITS)}\n\n"
        "Выберите раздел ниже."
    )
    kb = tg_types.InlineKeyboardMarkup()
    kb.row(
        tg_types.InlineKeyboardButton('⚙️ Настройки', callback_data='lzt_main'),
        tg_types.InlineKeyboardButton('ℹ️ Информация', callback_data='lzt_info'),
    )
    kb.row(
        tg_types.InlineKeyboardButton('⬆️ Обновить плагин', callback_data='lzt_upd_menu'),
        tg_types.InlineKeyboardButton('🗑 Удалить', callback_data='lzt_del_ask'),
    )
    kb.row(tg_types.InlineKeyboardButton('🔙 К списку плагинов', callback_data=CB_PLUGINS_LIST_OPEN))
    _tg_edit(chat_id, message_id, txt, kb)


def _plugin_info(chat_id, message_id=None) -> None:
    if not tg_types:
        return
    txt = f"ℹ️ <b>Официальные ссылки {_esc(NAME)}:</b>"
    kb = tg_types.InlineKeyboardMarkup()
    kb.row(tg_types.InlineKeyboardButton('📖 Инструкция', url=INSTRUCTION_URL))
    kb.row(
        tg_types.InlineKeyboardButton('💬 Чат', url=GROUP_URL),
        tg_types.InlineKeyboardButton('📢 Канал', url=CHANNEL_URL),
    )
    kb.row(tg_types.InlineKeyboardButton('👤 Мой Telegram', url=CREATOR_URL))
    kb.row(tg_types.InlineKeyboardButton('◀️ Назад', callback_data='lzt_home'))
    _tg_edit(chat_id, message_id, txt, kb)


def _plugin_update_menu(chat_id, message_id=None) -> None:
    txt = (
        f"⬆️ <b>Обновление {_esc(NAME)}</b>\n\n"
        f"Текущая версия: <b>{_esc(VERSION)}</b>\n\n"
        "Выберите способ обновления:"
    )
    kb = _make_kb([
        [('📥 Обновить локально (.py)', 'lzt_upd_local')],
        [('🌐 Обновить онлайн (GitHub)', 'lzt_upd_online')],
        [('◀️ Назад', 'lzt_home')],
    ])
    _tg_edit(chat_id, message_id, txt, kb)


def _install_local_update(raw_bytes: bytes, filename: str) -> str:
    if not str(filename or '').lower().endswith('.py'):
        raise ValueError('Ожидается файл с расширением .py')
    code = raw_bytes.decode('utf-8')
    compile(code, filename, 'exec')
    if 'UUID' not in code or 'BIND_TO_PRE_INIT' not in code:
        raise ValueError('Файл не похож на плагин FunPay Cardinal')
    target = Path(__file__).resolve()
    backup = Path(BACKUPS_DIR) / f'Auto-LZT-backup-{datetime.now().strftime("%Y%m%d-%H%M%S")}.py'
    backup.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        shutil.copy2(target, backup)
    tmp = target.with_name(target.name + '.tmp')
    tmp.write_text(code, encoding='utf-8')
    os.replace(tmp, target)
    return backup.name


def _online_update_worker(chat_id, message_id=None) -> None:
    if not GITHUB_UPDATE_URL:
        _tg_edit(chat_id, message_id, '❌ URL онлайн-обновления не задан.', _make_kb([[('◀️ Назад', 'lzt_upd_menu')]]))
        return
    try:
        r = requests.get(GITHUB_UPDATE_URL, timeout=20, proxies=_proxy_dict(cfg_get('proxy')))
        if r.status_code != 200 or not r.content:
            raise RuntimeError(f'HTTP {r.status_code}')
        bname = _install_local_update(r.content, 'Auto-LZT.py')
        _tg_edit(
            chat_id,
            message_id,
            f"✅ <b>Плагин обновлён онлайн!</b>\nРезервная копия: <code>{_esc(bname)}</code>\nПерезапустите Cardinal для применения.",
            _make_kb([[('◀️ Назад', 'lzt_home')]]),
        )
    except Exception as e:
        _tg_edit(
            chat_id,
            message_id,
            f"❌ <b>Не удалось обновить плагин онлайн</b>\n{_esc(str(e)[:250])}",
            _make_kb([[('◀️ Назад', 'lzt_upd_menu')]]),
        )


def _plugin_delete_confirm(chat_id, message_id=None) -> None:
    txt = (
        f"🗑 <b>Удаление плагина {_esc(NAME)}</b>\n\n"
        "Будет удалён файл плагина с диска. Настройки в <code>storage/plugins/auto_lzt</code> останутся на месте.\n"
        "Продолжить?"
    )
    kb = _make_kb([
        [('✅ Да, удалить файл плагина', 'lzt_del_yes')],
        [('◀️ Отмена', 'lzt_home')],
    ])
    _tg_edit(chat_id, message_id, txt, kb)


def _delete_plugin_from_disk(chat_id, message_id=None) -> None:
    try:
        target = Path(__file__).resolve()
        if target.exists():
            target.unlink()
        _tg_edit(
            chat_id,
            message_id,
            '✅ Файл плагина удалён. Перезапустите FunPay Cardinal.',
            _make_kb([[('🔙 К списку плагинов', CB_PLUGINS_LIST_OPEN)]]),
        )
    except Exception as e:
        _tg_edit(chat_id, message_id, f'❌ Ошибка удаления: {_esc(e)}', _make_kb([[('◀️ Назад', 'lzt_home')]]))


def _menu_main(chat_id, message_id=None) -> None:
    enabled = bool(cfg_get('plugin_enabled'))
    has_token = bool(str(cfg_get('api_token') or '').strip())
    lots = _cached_funpay_lots()
    with _bindings_lock:
        active_bindings = sum(1 for b in _bindings.values() if isinstance(b, dict) and b.get('enabled', True))
        total_bindings = len(_bindings)
    total_lots = max(len(lots), total_bindings)

    bal_line = ''
    if has_token and _last_profile.get('balance') is not None:
        bal_line = f" ({_fmt_rub(_last_profile.get('balance'))})"

    txt = (
        "⚙️ <b>Панель настроек</b>\n\n"
        f"• Плагин: {'🟢 Включено' if enabled else '🔴 Выключено'}\n"
        f"• LZT Market API: {'🟢 Подключён' + bal_line if has_token else '🔴 Не настроен'}\n"
        f"• Лоты: 🟢 Активных: {active_bindings} / Всего: {total_lots} шт."
    )
    kb = _make_kb([
        [('🏪 Аккаунт LZT Market', 'lzt_account')],
        [('⚙️ Настройки плагина', 'lzt_pset')],
        [(f'🔗 Настройки лотов · {total_lots}', 'lzt_lots:0:all')],
        [('📊 Статистика', 'lzt_stats')],
        [('◀️ Назад', 'lzt_home')],
    ])
    _tg_edit(chat_id, message_id, txt, kb)


def _menu_account(chat_id, message_id=None, notice: str = '') -> None:
    token = str(cfg_get('api_token') or '').strip()
    proxy = str(cfg_get('proxy') or '').strip()
    total_val = _last_profile.get('total_balance')
    if total_val is None:
        total_val = _last_profile.get('balance')
    bal_txt = _fmt_rub(total_val) if total_val is not None else '-'
    hold_txt = _fmt_rub(_last_profile.get('hold')) if _last_profile.get('hold') is not None else '-'
    uname = str(_last_profile.get('username') or '').strip()
    balances = list(_last_profile.get('balances') or [])
    saved_bid = str(cfg_get('balance_id') or '').strip()

    lines = [
        "🏪 <b>Аккаунт LZT Market</b>",
        "",
        f"🔑 API-ключ: <b>{_esc(_mask_key(token))}</b>",
        f"🛡 Прокси: <b>{_esc(_mask_proxy_url(proxy))}</b>",
    ]
    if uname:
        lines.append(f"👤 Профиль: <b>{_esc(uname)}</b>")
    lines.append("")
    if len(balances) > 1:
        lines.append(f"💰 Общий баланс: <b>{bal_txt}</b>")
        for b in balances:
            mark = ' ✅' if saved_bid and str(b.get('balance_id') or '') == saved_bid else ''
            lines.append(f"• {_esc(b.get('title'))}: <b>{_fmt_rub(b.get('balance'))}</b>{mark}")
    else:
        lines.append(f"💰 Баланс: <b>{bal_txt}</b>")
    lines.append(f"⏳ Холд: <b>{hold_txt}</b>")
    if notice:
        lines.extend(['', notice])

    rows: List[List[Tuple[str, str]]] = []
    if token:
        rows.append([('✏️ Изменить ключ', 'lzt_tok_ask'), ('🗑 Удалить ключ', 'lzt_tok_del')])
        rows.append([('🔄 Проверить баланс', 'lzt_bal_chk')])
        if len(balances) > 1:
            sel_name = 'Авто'
            if saved_bid.isdigit() and int(saved_bid) > 0:
                matched = next((b for b in balances if int(b.get('balance_id') or 0) == int(saved_bid)), None)
                if matched:
                    sel_name = str(matched.get('title') or f'#{saved_bid}')[:20]
            rows.append([(f'💳 Баланс для покупок: {sel_name}', 'lzt_bal_pick')])
    else:
        rows.append([('🔑 Добавить ключ', 'lzt_tok_ask')])

    if proxy:
        rows.append([('✏️ Изменить прокси', 'lzt_prx_set'), ('🗑 Удалить прокси', 'lzt_prx_del')])
    else:
        rows.append([('🛡 Добавить прокси', 'lzt_prx_set')])

    rows.append([('◀️ Назад', 'lzt_main')])
    _tg_edit(chat_id, message_id, '\n'.join(lines), _make_kb(rows))


def _menu_balance_pick(chat_id, message_id=None) -> None:
    balances = list(_last_profile.get('balances') or [])
    saved_bid = str(cfg_get('balance_id') or '').strip()
    lines = [
        "💳 <b>Выбор баланса LZT Market для покупок</b>",
        "",
        "В режиме «Авто» плагин сам выбирает баланс, на котором хватает средств.",
    ]
    rows: List[List[Tuple[str, str]]] = [
        [(f"{'✅ ' if not saved_bid else ''}Авто (любой доступный)", 'lzt_bal_set:0')],
    ]
    for b in balances:
        bid = int(b.get('balance_id') or 0)
        if bid <= 0:
            continue
        mark = '✅ ' if saved_bid == str(bid) else ''
        rows.append([(f"{mark}{str(b.get('title') or f'#{bid}')[:26]} - {_fmt_rub(b.get('balance'))}", f'lzt_bal_set:{bid}')])
    rows.append([('◀️ Назад', 'lzt_account')])
    _tg_edit(chat_id, message_id, '\n'.join(lines), _make_kb(rows))


def _menu_token_confirm(chat_id, message_id=None) -> None:
    if not tg_types:
        return
    txt = (
        "🔑 <b>Подключение LZT Market API</b>\n\n"
        "Вы уже создали API-токен на сайте LZT Market (с правами доступа <b>market</b>)?"
    )
    kb = tg_types.InlineKeyboardMarkup()
    kb.row(tg_types.InlineKeyboardButton('🌐 Открыть LZT Market', url=LZT_SITE_URL))
    kb.row(tg_types.InlineKeyboardButton('✅ Да, ввести ключ', callback_data='lzt_tok_input'))
    kb.row(tg_types.InlineKeyboardButton('◀️ Назад', callback_data='lzt_account'))
    _tg_edit(chat_id, message_id, txt, kb)


def _menu_plugin_settings(chat_id, message_id=None) -> None:
    enabled = bool(cfg_get('plugin_enabled'))
    dbs = _load_databases_meta()['databases']
    txt = (
        "⚙️ <b>Настройки плагина</b>\n\n"
        f"• Состояние: {'🟢 включён' if enabled else '🔴 выключен'}\n"
        f"• Автодеактивация: {'ВКЛ' if _autodeact_enabled() else 'ВЫКЛ'}\n"
        f"• Автовозврат: {'ВКЛ' if cfg_get('auto_refund_enabled') else 'ВЫКЛ'}\n"
        f"• Защита от убытка: {'ВКЛ' if cfg_get('loss_protection') else 'ВЫКЛ'}\n"
        f"• Уведомления: {'ВКЛ' if cfg_get('notifications_enabled') else 'ВЫКЛ'}\n"
        f"• Баз аккаунтов: {len(dbs)} шт.\n\n"
        "Выберите категорию:"
    )
    kb = _make_kb([
        [(f'🧩 Плагин: {_onoff(enabled)}', 'lzt_toggle_plugin')],
        [('📦 Заказы и выдача', 'lzt_ord_set')],
        [('🔔 Уведомления', 'lzt_notif')],
        [('🛡 Безопасность', 'lzt_safety')],
        [(f'🗃 Базы аккаунтов · {len(dbs)}', 'lzt_dbs:0')],
        [('🧰 Обслуживание', 'lzt_maint')],
        [('◀️ Назад', 'lzt_main')],
    ])
    _tg_edit(chat_id, message_id, txt, kb)


def _menu_order_settings(chat_id, message_id=None) -> None:
    autodeact = _autodeact_enabled()
    sold_act = str(cfg_get('sold_item_action') or 'wait_seller').strip().lower()
    sold_lbl = '💸 Автовозврат' if sold_act == 'auto_refund' else '⏳ Ждать продавца'
    txt = (
        "📦 <b>Заказы и выдача</b>\n\n"
        f"🚨 Если товар продан/удалён: <b>{sold_lbl}</b>\n"
        f"↩️ Автовозврат при прочих ошибках: <b>{'ВКЛ' if cfg_get('auto_refund_enabled') else 'ВЫКЛ'}</b>\n"
        f"🔌 Автодеактивация без стока/баланса: <b>{'ВКЛ' if autodeact else 'ВЫКЛ'}</b>\n"
        f"🔄 Включать лоты после пополнения: <b>{'ВКЛ' if cfg_get('auto_reenable_api_lots') else 'ВЫКЛ'}</b>\n"
        f"🔐 Команды (!инфо / !код / !почта / !сда): <b>{'ВКЛ' if cfg_get('buyer_code_commands_enabled') else 'ВЫКЛ'}</b>\n"
        f"📦 Команда !сток_IDЛОТА: <b>{'ВКЛ' if cfg_get('buyer_stock_command_enabled') else 'ВЫКЛ'}</b>"
    )
    kb = _make_kb([
        [(f'🚨 Товар продан: {sold_lbl}', 'lzt_tog_sold')],
        [(f"↩️ Автовозврат: {'ВКЛ' if cfg_get('auto_refund_enabled') else 'ВЫКЛ'}", 'lzt_tog:auto_refund_enabled')],
        [(f"🔌 Автодеактивация: {'ВКЛ' if autodeact else 'ВЫКЛ'}", 'lzt_tog_autodeact')],
        [(f"🔄 Включать после пополнения: {'ВКЛ' if cfg_get('auto_reenable_api_lots') else 'ВЫКЛ'}", 'lzt_tog:auto_reenable_api_lots')],
        [(f"🔐 Команды !инфо / !код / !почта / !сда: {'ВКЛ' if cfg_get('buyer_code_commands_enabled') else 'ВЫКЛ'}", 'lzt_tog:buyer_code_commands_enabled')],
        [(f"📦 Команда !сток_IDЛОТА: {'ВКЛ' if cfg_get('buyer_stock_command_enabled') else 'ВЫКЛ'}", 'lzt_tog:buyer_stock_command_enabled')],
        [('💬 Сообщения покупателю', 'lzt_msgs')],
        [('◀️ Назад', 'lzt_pset')],
    ])
    _tg_edit(chat_id, message_id, txt, kb)


def _menu_notifications(chat_id, message_id=None) -> None:
    txt = (
        "🔔 <b>Уведомления Telegram</b>\n\n"
        f"• Общий переключатель: {_onoff(cfg_get('notifications_enabled'))}\n"
        f"• Порог низкого баланса: <b>{_fmt_rub(cfg_get('low_balance_threshold_rub'))}</b>\n"
        f"• Интервал проверки баланса: <b>{int(cfg_get('balance_check_interval_min') or 10)} мин.</b>"
    )
    kb = _make_kb([
        [(f"🔔 Уведомления: {_onoff(cfg_get('notifications_enabled'))}", 'lzt_ntog:notifications_enabled')],
        [(f"🛒 Новые заказы: {_onoff(cfg_get('notify_new_order'))}", 'lzt_ntog:notify_new_order')],
        [(f"✅ Успешные выдачи: {_onoff(cfg_get('notify_success'))}", 'lzt_ntog:notify_success')],
        [(f"⚠️ Сбои / ручная проверка: {_onoff(cfg_get('notify_failure'))}", 'lzt_ntog:notify_failure')],
        [(f"💰 Низкий баланс: {_onoff(cfg_get('notify_low_balance'))}", 'lzt_ntog:notify_low_balance')],
        [(f"🔌 Отключение лотов: {_onoff(cfg_get('notify_out_of_stock'))}", 'lzt_ntog:notify_out_of_stock')],
        [('💰 Изменить порог баланса', 'lzt_set_lowbal')],
        [('◀️ Назад', 'lzt_pset')],
    ])
    _tg_edit(chat_id, message_id, txt, kb)


def _menu_safety(chat_id, message_id=None) -> None:
    margin = float(cfg_get('loss_min_margin_percent') or 0.0)
    txt = (
        "🛡 <b>Безопасность</b>\n\n"
        f"• Защита от продажи в убыток: <b>{_onoff(cfg_get('loss_protection'))}</b>\n"
        f"• Минимальная маржа: <b>{margin:.0f}%</b>\n"
        f"• Матчинг по названию лота: <b>{_onoff(cfg_get('match_by_title'))}</b>\n"
        f"• Макс. шт. в одном заказе: <b>{int(cfg_get('max_order_qty') or 20)}</b>"
    )
    kb = _make_kb([
        [(f"🛡 Защита от убытка: {_onoff(cfg_get('loss_protection'))}", 'lzt_stog:loss_protection')],
        [(f'📈 Мин. маржа: {margin:.0f}%', 'lzt_set_margin')],
        [(f"🔎 Матчинг по названию: {_onoff(cfg_get('match_by_title'))}", 'lzt_stog:match_by_title')],
        [(f"🔢 Лимит qty: {int(cfg_get('max_order_qty') or 20)}", 'lzt_set_maxqty')],
        [('◀️ Назад', 'lzt_pset')],
    ])
    _tg_edit(chat_id, message_id, txt, kb)


def _menu_buyer_messages(chat_id, message_id=None) -> None:
    msgs = _buyer_messages()
    lines = ['💬 <b>Сообщения покупателю (по умолчанию)</b>', '', 'Переменные: <code>{order_id}</code>, <code>{product_title}</code>, <code>{qty}</code>, <code>{order_url}</code>', '']
    rows: List[List[Tuple[str, str]]] = []
    for k, label in BUYER_MESSAGE_LABELS.items():
        preview = (msgs.get(k) or '').replace('\n', ' ')[:45]
        lines.append(f'• <b>{_esc(label)}</b>: {_esc(preview)}...')
        rows.append([(f'✏️ {label}', f'lzt_msg_ed:{k}')])
    rows.append([('♻️ Сбросить по умолчанию', 'lzt_msg_rst')])
    rows.append([('◀️ Назад', 'lzt_ord_set')])
    _tg_edit(chat_id, message_id, '\n'.join(lines), _make_kb(rows))


def _menu_lot_buyer_messages(chat_id, message_id, lot_id: str) -> None:
    lot_id = str(lot_id)
    overrides = _lot_buyer_messages(lot_id)
    with _bindings_lock:
        b = _bindings.get(lot_id) or {}
    title = str(b.get('lot_name') or f'LOT {lot_id}')
    lines = [
        f'💬 <b>Сообщения для лота #{_esc(lot_id)}</b>',
        f'🏷 {_esc(title[:60])}',
        '',
        'Настроенные здесь шаблоны действуют только для этого лота.',
        '',
    ]
    rows: List[List[Tuple[str, str]]] = []
    for k, label in BUYER_MESSAGE_LABELS.items():
        mark = '✅ своё' if k in overrides else 'общий'
        lines.append(f'• <b>{_esc(label)}</b>: {mark}')
        rows.append([(f'✏️ {label} ({mark})', f'lzt_lm_ed:{lot_id}:{k}')])
    if overrides:
        rows.append([('♻️ Сбросить шаблоны лота', f'lzt_lm_rst:{lot_id}')])
    rows.append([('◀️ К лоту', f'lzt_ld:{lot_id}')])
    _tg_edit(chat_id, message_id, '\n'.join(lines), _make_kb(rows))


def _menu_maintenance(chat_id, message_id=None) -> None:
    with _orders_lock:
        pend_cnt = len(_pending)
        proc_cnt = len(_processed)
    with _purchased_lock:
        purch_cnt = len(_purchased)
    txt = (
        "🧰 <b>Обслуживание</b>\n\n"
        f"• Активных заказов в работе: <b>{pend_cnt}</b>\n"
        f"• Обработанных заказов: <b>{proc_cnt}</b>\n"
        f"• Купленных аккаунтов в кэше кодов: <b>{purch_cnt}</b>"
    )
    kb = _make_kb([
        [('📄 Последние логи', 'lzt_logs')],
        [('💾 Бэкапы', 'lzt_backups')],
        [('◀️ Назад', 'lzt_pset')],
    ])
    _tg_edit(chat_id, message_id, txt, kb)


def _menu_backups(chat_id, message_id=None) -> None:
    txt = (
        "💾 <b>Бэкапы конфигурации</b>\n\n"
        "Экспортируйте или восстановите все настройки, привязки лотов и базы аккаунтов одним ZIP-архивом."
    )
    kb = _make_kb([
        [('💾 Экспорт бэкапа (.zip)', 'lzt_cfg_exp')],
        [('📥 Импорт бэкапа', 'lzt_cfg_imp')],
        [('◀️ Назад', 'lzt_maint')],
    ])
    _tg_edit(chat_id, message_id, txt, kb)


def _menu_logs(chat_id, message_id=None) -> None:
    tail = _read_log_tail(28)
    if len(tail) > 3500:
        tail = tail[-3500:]
    txt = f"📄 <b>Последние строки лога</b>\n\n<pre>{_esc(tail)}</pre>"
    kb = _make_kb([
        [('🔄 Обновить', 'lzt_logs'), ('📎 Скачать файл', 'lzt_logs_dl')],
        [('◀️ Назад', 'lzt_maint')],
    ])
    _tg_edit(chat_id, message_id, txt, kb)


def _menu_databases(chat_id, message_id=None, page: int = 0) -> None:
    dbs = _load_databases_meta()['databases']
    total = len(dbs)
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    chunk = dbs[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]

    lines = [
        f"🗃 <b>Базы аккаунтов ({total})</b>",
        "",
        "Локальные базы можно пополнять вручную (строками / .txt) или докупать аккаунты с LZT Market по ссылке поиска.",
    ]
    rows: List[List[Tuple[str, str]]] = [
        [('➕ Создать базу', 'lzt_db_new')],
    ]
    for db in chunk:
        stock = _database_stock(db['id'])
        icon = '🔗' if db.get('search_url') else '🗃'
        rows.append([(f"{icon} {db['name'][:32]} · {stock} шт.", f"lzt_db_v:{db['id']}")])
    nav = []
    if page > 0:
        nav.append(('◀️', f'lzt_dbs:{page - 1}'))
    if pages > 1:
        nav.append((f'{page + 1}/{pages}', f'lzt_dbs:{page}'))
    if page + 1 < pages:
        nav.append(('▶️', f'lzt_dbs:{page + 1}'))
    if nav:
        rows.append(nav)
    rows.append([('◀️ Назад', 'lzt_pset')])
    _tg_edit(chat_id, message_id, '\n'.join(lines), _make_kb(rows))


def _menu_database_create_source(chat_id, message_id=None) -> None:
    txt = (
        "➕ <b>Создание базы аккаунтов</b>\n\n"
        "Выберите тип базы:\n"
        "• <b>Ручная база</b> - добавление аккаунтов текстом или .txt файлом\n"
        "• <b>С привязкой к поиску LZT</b> - можно и загружать вручную, и пополнять закупкой с LZT Market"
    )
    kb = _make_kb([
        [('📝 Ручная база', 'lzt_db_nm')],
        [('🔗 База с поиском LZT Market', 'lzt_db_nl')],
        [('◀️ Назад', 'lzt_dbs:0')],
    ])
    _tg_edit(chat_id, message_id, txt, kb)


def _menu_database_detail(chat_id, message_id, database_id: str, notice: str = '') -> None:
    db = _database_by_id(database_id)
    if not db:
        _menu_databases(chat_id, message_id, 0)
        return
    stock = _database_stock(database_id)
    reserved = _database_reserved_count(database_id)
    refs = _database_references(database_id)
    surl = str(db.get('search_url') or '').strip()

    lines = [
        f"🗃 <b>{_esc(db['name'])}</b>",
        f"• Доступно: <b>{stock} шт.</b>" + (f" (в резерве: {reserved})" if reserved else ''),
        f"• Добавлено всего: <b>{int(db.get('total_added') or 0)}</b> · Продано: <b>{int(db.get('total_sold') or 0)}</b>",
        f"• Привязано лотов: <b>{len(refs)}</b>",
    ]
    if surl:
        lines.append(f"• Ссылка поиска LZT: <code>{_esc(surl[:70])}</code>")
    if notice:
        lines.extend(['', notice])

    rows: List[List[Tuple[str, str]]] = [
        [('➕ Добавить строками / .txt', f'lzt_db_add:{database_id}')],
    ]
    if surl:
        rows.append([('🛒 Пополнить с LZT Market', f'lzt_db_buy:{database_id}')])
        rows.append([('🔗 Изменить ссылку поиска LZT', f'lzt_db_url:{database_id}')])
    else:
        rows.append([('🔗 Привязать ссылку поиска LZT', f'lzt_db_url:{database_id}')])
    rows.extend([
        [('📋 Просмотр аккаунтов', f'lzt_db_ls:{database_id}:0'), ('📤 Экспорт .txt', f'lzt_db_exp:{database_id}')],
        [('✏️ Переименовать', f'lzt_db_ren:{database_id}'), ('🧹 Очистить базу', f'lzt_db_clr:{database_id}')],
        [('🗑 Удалить базу', f'lzt_db_del:{database_id}')],
        [('◀️ К базам', 'lzt_dbs:0')],
    ])
    _tg_edit(chat_id, message_id, '\n'.join(lines), _make_kb(rows))


def _menu_database_items(chat_id, message_id, database_id: str, page: int = 0) -> None:
    db = _database_by_id(database_id)
    if not db:
        _menu_databases(chat_id, message_id, 0)
        return
    vals = _load_database_inventory(database_id).get('available', [])
    per_page = 10
    total = len(vals)
    pages = max(1, (total + per_page - 1) // per_page)
    page = max(0, min(page, pages - 1))
    chunk = vals[page * per_page:(page + 1) * per_page]

    lines = [f"📋 <b>{_esc(db['name'])}</b> ({total} шт.)", '']
    if not chunk:
        lines.append('База пуста.')
    else:
        start = page * per_page + 1
        for idx, val in enumerate(chunk, start):
            preview = val if len(val) <= 60 else val[:57] + '...'
            lines.append(f'{idx}. <code>{_esc(preview)}</code>')

    rows: List[List[Tuple[str, str]]] = []
    nav = []
    if page > 0:
        nav.append(('◀️', f'lzt_db_ls:{database_id}:{page - 1}'))
    if pages > 1:
        nav.append((f'{page + 1}/{pages}', f'lzt_db_ls:{database_id}:{page}'))
    if page + 1 < pages:
        nav.append(('▶️', f'lzt_db_ls:{database_id}:{page + 1}'))
    if nav:
        rows.append(nav)
    rows.append([('◀️ К базе', f'lzt_db_v:{database_id}')])
    _tg_edit(chat_id, message_id, '\n'.join(lines), _make_kb(rows))


def _menu_database_delete_confirm(chat_id, message_id, database_id: str) -> None:
    db = _database_by_id(database_id)
    if not db:
        _menu_databases(chat_id, message_id, 0)
        return
    txt = f"🗑 Удалить базу <b>{_esc(db['name'])}</b> и все её остатки?"
    kb = _make_kb([
        [('✅ Да, удалить', f'lzt_db_dely:{database_id}')],
        [('◀️ Отмена', f'lzt_db_v:{database_id}')],
    ])
    _tg_edit(chat_id, message_id, txt, kb)


def _menu_lot_settings(chat_id, message_id=None, page: int = 0, section: str = 'all', notice: str = '') -> None:
    lots = _cached_funpay_lots()
    with _bindings_lock:
        bmap = {str(k): _normalize_binding(v) for k, v in _bindings.items()}

    filtered = []
    for item in lots:
        lid = str(item.get('lot_id'))
        is_bound = lid in bmap
        if section == 'bound' and not is_bound:
            continue
        if section == 'new' and is_bound:
            continue
        filtered.append(item)

    total = len(filtered)
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    chunk = filtered[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]

    bound_cnt = sum(1 for x in lots if str(x.get('lot_id')) in bmap)
    new_cnt = len(lots) - bound_cnt

    lines = [
        f"🔗 <b>Настройки лотов ({len(lots)})</b>",
        f"• Привязано: <b>{bound_cnt}</b> · Новых: <b>{new_cnt}</b>",
    ]
    if notice:
        lines.extend(['', notice])

    rows: List[List[Tuple[str, str]]] = [
        [('🔄 Найти лоты', 'lzt_lots_find'), ('➕ Добавить LOT ID', 'lzt_lot_add')],
        [('⚙️ Массовые действия', 'lzt_lot_gen')],
        [
            (f"{'• ' if section == 'all' else ''}Все ({len(lots)})", 'lzt_lots:0:all'),
            (f"{'• ' if section == 'bound' else ''}Привязаны ({bound_cnt})", 'lzt_lots:0:bound'),
            (f"{'• ' if section == 'new' else ''}Новые ({new_cnt})", 'lzt_lots:0:new'),
        ],
    ]

    for item in chunk:
        lid = str(item.get('lot_id'))
        title = str(item.get('title') or f'LOT {lid}')[:32]
        b = bmap.get(lid)
        if b:
            icon = '🟢' if b.get('enabled', True) else '🔴'
            sicon = _service_icon(b.get('service_type'))
            rows.append([(f'{icon} {sicon} {title}', f'lzt_ld:{lid}')])
        else:
            rows.append([(f'🆕 {title}', f'lzt_ld:{lid}')])

    nav = []
    if page > 0:
        nav.append(('◀️', f'lzt_lots:{page - 1}:{section}'))
    if pages > 1:
        nav.append((f'{page + 1}/{pages}', f'lzt_lots:{page}:{section}'))
    if page + 1 < pages:
        nav.append(('▶️', f'lzt_lots:{page + 1}:{section}'))
    if nav:
        rows.append(nav)

    rows.append([('📦 Категории LZT', 'lzt_cats:0')])
    rows.append([('◀️ Назад', 'lzt_main')])
    _tg_edit(chat_id, message_id, '\n'.join(lines), _make_kb(rows))


def _menu_lot_general(chat_id, message_id=None) -> None:
    ids = _bulk_lot_ids()
    txt = (
        f"⚙️ <b>Массовые действия с лотами ({len(ids)})</b>\n\n"
        "Можно массово включить/выключить все лоты плагина на FunPay или очистить список."
    )
    kb = _make_kb([
        [('🟢 Включить все лоты на FP', 'lzt_bulk_on')],
        [('🔴 Выключить все лоты на FP', 'lzt_bulk_off')],
        [('🧹 Убрать все лоты из плагина', 'lzt_bulk_clr')],
        [('◀️ К лотам', 'lzt_lots:0:all')],
    ])
    _tg_edit(chat_id, message_id, txt, kb)


def _menu_lot_detail(chat_id, message_id, lot_id: str, notice: str = '') -> None:
    lot_id = str(lot_id)
    cached = next((x for x in _cached_funpay_lots() if str(x.get('lot_id')) == lot_id), None)
    with _bindings_lock:
        raw_b = _bindings.get(lot_id)
    b = _normalize_binding(raw_b) if raw_b else None

    title = (b.get('lot_name') if b else '') or (cached.get('title') if cached else '') or f'LOT {lot_id}'
    fp_active = bool(cached.get('active', True)) if cached else True

    lines = [
        f"🏷 <b>{_esc(title)}</b>",
        f"LOT ID: <code>{_esc(lot_id)}</code>",
        f"FunPay: {'🟢 включён' if fp_active else '🔴 выключен'}",
        "",
    ]

    rows: List[List[Tuple[str, str]]] = []
    if not b:
        lines.append('Источник выдачи ещё не выбран.')
        if notice:
            lines.extend(['', notice])
        rows.append([('🔗 Выбрать источник выдачи', f'lzt_lt:{lot_id}')])
        rows.append([('🗑 Удалить лот', f'lzt_ldel:{lot_id}')])
        rows.append([('🔙 К лотам', 'lzt_lots:0:all')])
        _tg_edit(chat_id, message_id, '\n'.join(lines), _make_kb(rows))
        return

    stype = str(b.get('service_type') or 'search_url')
    qty_per_unit = max(1, int(b.get('qty_per_unit') or 1))
    max_price = float(b.get('max_price') or 0.0)
    enabled = bool(b.get('enabled', True))

    stock_txt = '-'
    try:
        if stype == 'database':
            _, st_cnt, _ = _binding_source_stock(b, max_age=5.0)
            stock_txt = f'{st_cnt or 0} шт.'
        else:
            ok_st, st_cnt, min_p = _binding_source_stock(b, max_age=60.0)
            if st_cnt is not None:
                stock_txt = f'{st_cnt} шт.' + (f' (от {_fmt_rub(min_p)})' if min_p else '')
    except Exception:
        stock_txt = 'ошибка проверки'

    lines.append(f"Режим: {_service_icon(stype)} <b>{_esc(_service_label(stype))}</b>")

    if stype == 'search_url':
        surl = str(b.get('search_url') or '')
        lines.append(f"Ссылка LZT: <code>{_esc(surl[:70])}{'...' if len(surl) > 70 else ''}</code>")
        lines.append(f"Макс. цена закупки: <b>{_fmt_rub(max_price) if max_price > 0 else 'по фильтрам ссылки'}</b>")
        lines.append(f"За 1 единицу заказа: <b>×{qty_per_unit}</b>")
    elif stype == 'category':
        slug = str(b.get('category_slug') or 'steam')
        cat_name = LZT_CATEGORY_MAP.get(slug, (slug.title(), 0))[0]
        orig_name = LZT_ORIGINS.get(str(b.get('origin') or 'any'), 'Любое')
        lines.append(f"Категория: <b>{_esc(cat_name)}</b> ({_esc(orig_name)})")
        lines.append(f"Макс. цена закупки: <b>{_fmt_rub(max_price) if max_price > 0 else 'без лимита'}</b>")
        lines.append(f"За 1 единицу заказа: <b>×{qty_per_unit}</b>")
    elif stype == 'item_id':
        lines.append(f"Товар LZT: <code>{int(b.get('item_id') or 0)}</code>")
        lines.append(f"Макс. цена закупки: <b>{_fmt_rub(max_price) if max_price > 0 else 'без лимита'}</b>")
    elif stype == 'database':
        db = _database_by_id(str(b.get('database_id') or ''))
        db_name = db['name'] if db else 'не выбрана'
        lines.append(f"База данных: 🗃 <b>{_esc(db_name)}</b>")
        lines.append(f"За 1 единицу заказа: <b>×{qty_per_unit}</b>")

    lines.append(f"Доступно по источнику: <b>{_esc(stock_txt)}</b>")
    lines.append(f"Наличие на FunPay: <b>{_esc(_fp_amount_label(b))}</b>")
    lines.append(f"После выдачи: <b>{_esc(_after_sale_label(b))}</b>")
    if notice:
        lines.extend(['', notice])

    lot_is_on = bool(enabled and fp_active)
    rows.append([(f"{'🟢' if lot_is_on else '🔴'} Лот: {'ВКЛ' if lot_is_on else 'ВЫКЛ'}", f'lzt_l_tog:{lot_id}')])
    rows.append([(f"🚚 Режим: {_service_label(stype)}", f'lzt_lt:{lot_id}')])

    if stype == 'search_url':
        rows.append([('🔗 Изменить ссылку поиска LZT', f'lzt_lsurl:{lot_id}')])
        rows.append([(f"💰 Макс. цена: {_fmt_rub(max_price) if max_price > 0 else 'нет'}", f'lzt_lmaxp:{lot_id}')])
        rows.append([(f'🔢 Количество за покупку: ×{qty_per_unit}', f'lzt_lqty:{lot_id}')])
    elif stype == 'category':
        slug = str(b.get('category_slug') or 'steam')
        cat_name = LZT_CATEGORY_MAP.get(slug, (slug.title(), 0))[0]
        orig_name = LZT_ORIGINS.get(str(b.get('origin') or 'any'), 'Любое')
        rows.append([(f'🎯 Категория: {cat_name}', f'lzt_lcat:{lot_id}:0')])
        rows.append([(f'🏷 Происхождение: {orig_name}', f'lzt_lorig:{lot_id}')])
        rows.append([(f"💰 Макс. цена: {_fmt_rub(max_price) if max_price > 0 else 'нет'}", f'lzt_lmaxp:{lot_id}')])
        rows.append([(f'🔢 Количество за покупку: ×{qty_per_unit}', f'lzt_lqty:{lot_id}')])
    elif stype == 'item_id':
        rows.append([(f"🆔 Товар LZT: #{int(b.get('item_id') or 0)}", f'lzt_litem:{lot_id}')])
        rows.append([(f"💰 Макс. цена: {_fmt_rub(max_price) if max_price > 0 else 'нет'}", f'lzt_lmaxp:{lot_id}')])
    elif stype == 'database':
        db = _database_by_id(str(b.get('database_id') or ''))
        db_name = db['name'] if db else 'выбрать'
        rows.append([(f'🗃 База данных: {db_name[:28]}', f'lzt_ldb:{lot_id}:0')])
        rows.append([(f'🔢 Количество за покупку: ×{qty_per_unit}', f'lzt_lqty:{lot_id}')])

    rows.append([(f'📦 Наличие на FunPay: {_fp_amount_label(b)}', f'lzt_lfpa:{lot_id}')])
    rows.append([(f'⏱ После выдачи: {_after_sale_label(b)}', f'lzt_las:{lot_id}')])
    rows.append([('💬 Сообщения покупателю', f'lzt_lm:{lot_id}')])
    rows.append([('🗑 Удалить лот', f'lzt_ldel:{lot_id}')])
    rows.append([('🔙 К лотам', 'lzt_lots:0:all')])
    _tg_edit(chat_id, message_id, '\n'.join(lines), _make_kb(rows))


def _fp_amount_label(binding: Dict[str, Any]) -> str:
    mode = str(binding.get('fp_amount_mode') or 'off').strip().lower()
    if mode == 'by_stock':
        return '📊 По стоку'
    if mode == 'fixed':
        val = max(1, int(binding.get('fp_amount_value') or 1))
        return f'🔢 Фикс: {val} шт.'
    return 'Не менять'


def _menu_lot_fp_amount(chat_id, message_id, lot_id: str) -> None:
    lot_id = str(lot_id)
    with _bindings_lock:
        b = _normalize_binding(_bindings.get(lot_id) or {})
    cur = _fp_amount_label(b)
    txt = (
        f"📦 <b>Наличие товара на FunPay (лот #{_esc(lot_id)})</b>\n\n"
        f"Текущий режим: <b>{_esc(cur)}</b>\n\n"
        "Плагин сам будет выставлять количество (amount) в лоте на FunPay после каждой продажи и при проверке стока, чтобы лот не уходил в 0:\n"
        "• <b>📊 По стоку</b> - столько, сколько реально доступно в источнике\n"
        "• <b>🔢 Заданное число</b> - всегда держать указанное вами количество (пока есть сток)\n"
        "• <b>🔴 Не менять</b> - управлять количеством на FunPay вручную"
    )
    kb = _make_kb([
        [('📊 По наличию источника', f'lzt_lfpa_s:{lot_id}:by_stock')],
        [('🔢 Задать своё количество', f'lzt_lfpa_fix:{lot_id}')],
        [('🔴 Не менять', f'lzt_lfpa_s:{lot_id}:off')],
        [('◀️ К лоту', f'lzt_ld:{lot_id}')],
    ])
    _tg_edit(chat_id, message_id, txt, kb)


def _after_sale_label(binding: Dict[str, Any]) -> str:
    mode = str(binding.get('after_sale_mode') or 'keep').strip().lower()
    if mode == 'delete_after':
        return '🗑 Удалить сразу после покупки'
    if mode == 'by_count':
        lim = max(1, int(binding.get('after_sale_limit') or 1))
        cnt = max(0, int(binding.get('after_sale_count') or 0))
        return f'🔢 Удалить после {lim} шт. ({cnt}/{lim})'
    return '♾ Оставлять активным'


def _menu_lot_after_sale(chat_id, message_id, lot_id: str) -> None:
    lot_id = str(lot_id)
    with _bindings_lock:
        b = _normalize_binding(_bindings.get(lot_id) or {})
    cur = _after_sale_label(b)
    txt = (
        f"⏱ <b>Поведение лота #{_esc(lot_id)} после выдачи</b>\n\n"
        f"Текущий режим: <b>{_esc(cur)}</b>\n\n"
        "Выберите, что делать с этим лотом после успешной выдачи аккаунта:"
    )
    kb = _make_kb([
        [('♾ Оставлять активным', f'lzt_las_s:{lot_id}:keep')],
        [('🔢 Удалить после N продаж', f'lzt_las_cnt:{lot_id}')],
        [('🗑 Удалить сразу после покупки', f'lzt_las_s:{lot_id}:delete_after')],
        [('◀️ К лоту', f'lzt_ld:{lot_id}')],
    ])
    _tg_edit(chat_id, message_id, txt, kb)


def _menu_lot_delete_menu(chat_id, message_id, lot_id: str) -> None:
    lot_id = str(lot_id)
    cached = next((x for x in _cached_funpay_lots() if str(x.get('lot_id')) == lot_id), None)
    with _bindings_lock:
        b = _bindings.get(lot_id) or {}
    title = str(b.get('lot_name') or (cached.get('title') if cached else '') or f'LOT {lot_id}')
    txt = (
        f"🗑 <b>Удаление лота #{_esc(lot_id)}</b>\n"
        f"🏷 {_esc(title[:60])}\n\n"
        "Выберите способ удаления:"
    )
    kb = _make_kb([
        [('🧩 Удалить только из плагина', f'lzt_ldel_pl:{lot_id}')],
        [('💥 Удалить из плагина и с FunPay', f'lzt_ldel_fp:{lot_id}')],
        [('◀️ Отмена', f'lzt_ld:{lot_id}')],
    ])
    _tg_edit(chat_id, message_id, txt, kb)


def _menu_lot_delete_fp_confirm(chat_id, message_id, lot_id: str) -> None:
    txt = (
        f"⚠️ <b>Подтверждение удаления с FunPay</b>\n\n"
        f"Лот <code>#{_esc(lot_id)}</code> будет удалён и из плагина, и с сайта FunPay без возможности восстановления.\n"
        "Точно удалить?"
    )
    kb = _make_kb([
        [('✅ Да, удалить с FunPay', f'lzt_ldel_fpy:{lot_id}')],
        [('◀️ Отмена', f'lzt_ldel:{lot_id}')],
    ])
    _tg_edit(chat_id, message_id, txt, kb)


def _menu_lot_type_pick(chat_id, message_id, lot_id: str) -> None:
    txt = (
        f"🔗 <b>Выбор источника для лота #{_esc(lot_id)}</b>\n\n"
        "• <b>🔗 По ссылке поиска LZT</b> - вставьте ссылку с любыми фильтрами с lzt.market, плагин купит самый дешёвый подходящий аккаунт\n"
        "• <b>🎯 Категория LZT Market</b> - выбор категории (Steam, Riot, Minecraft и др.), происхождения и макс. цены\n"
        "• <b>🆔 Конкретный товар LZT</b> - привязка к одному item_id на LZT Market\n"
        "• <b>🗃 База аккаунтов</b> - выдача из вашей локальной базы"
    )
    kb = _make_kb([
        [('🔗 По ссылке поиска LZT Market', f'lzt_lsurl:{lot_id}')],
        [('🎯 Категория LZT Market', f'lzt_lcat:{lot_id}:0')],
        [('🆔 Конкретный товар LZT (item_id)', f'lzt_litem:{lot_id}')],
        [('🗃 База аккаунтов', f'lzt_ldb:{lot_id}:0')],
        [('◀️ Назад', f'lzt_ld:{lot_id}')],
    ])
    _tg_edit(chat_id, message_id, txt, kb)


def _menu_lot_category_pick(chat_id, message_id, lot_id: str, page: int = 0) -> None:
    total = len(LZT_CATEGORIES)
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    chunk = LZT_CATEGORIES[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]

    txt = f"🎯 <b>Выберите категорию LZT Market для лота #{_esc(lot_id)}</b>"
    rows: List[List[Tuple[str, str]]] = []
    for slug, title, _ in chunk:
        rows.append([(f'📦 {title}', f'lzt_lcat_s:{lot_id}:{slug}')])
    nav = []
    if page > 0:
        nav.append(('◀️', f'lzt_lcat:{lot_id}:{page - 1}'))
    if pages > 1:
        nav.append((f'{page + 1}/{pages}', f'lzt_lcat:{lot_id}:{page}'))
    if page + 1 < pages:
        nav.append(('▶️', f'lzt_lcat:{lot_id}:{page + 1}'))
    if nav:
        rows.append(nav)
    rows.append([('◀️ Назад', f'lzt_lt:{lot_id}')])
    _tg_edit(chat_id, message_id, txt, _make_kb(rows))


def _menu_lot_origin_pick(chat_id, message_id, lot_id: str) -> None:
    txt = f"🏷 <b>Выберите происхождение аккаунтов для лота #{_esc(lot_id)}</b>"
    rows: List[List[Tuple[str, str]]] = []
    for code, label in LZT_ORIGINS.items():
        rows.append([(label, f'lzt_lorig_s:{lot_id}:{code}')])
    rows.append([('◀️ Назад', f'lzt_ld:{lot_id}')])
    _tg_edit(chat_id, message_id, txt, _make_kb(rows))


def _menu_lot_database_pick(chat_id, message_id, lot_id: str, page: int = 0) -> None:
    dbs = _load_databases_meta()['databases']
    total = len(dbs)
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    chunk = dbs[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]

    lines = [f"🗃 <b>Выберите базу аккаунтов для лота #{_esc(lot_id)}</b>"]
    if not dbs:
        lines.append('\nУ вас пока нет созданных баз аккаунтов.')
    rows: List[List[Tuple[str, str]]] = []
    for db in chunk:
        stock = _database_stock(db['id'])
        rows.append([(f"🗃 {db['name'][:30]} · {stock} шт.", f"lzt_ldb_s:{lot_id}:{db['id']}")])
    nav = []
    if page > 0:
        nav.append(('◀️', f'lzt_ldb:{lot_id}:{page - 1}'))
    if pages > 1:
        nav.append((f'{page + 1}/{pages}', f'lzt_ldb:{lot_id}:{page}'))
    if page + 1 < pages:
        nav.append(('▶️', f'lzt_ldb:{lot_id}:{page + 1}'))
    if nav:
        rows.append(nav)
    rows.append([('➕ Создать базу', 'lzt_db_new')])
    rows.append([('◀️ Назад', f'lzt_lt:{lot_id}')])
    _tg_edit(chat_id, message_id, '\n'.join(lines), _make_kb(rows))


def _menu_categories(chat_id, message_id=None, page: int = 0) -> None:
    try:
        cats = _get_categories_cached(force=False)
    except Exception as e:
        _tg_edit(chat_id, message_id, f'⚠️ Не удалось загрузить категории LZT Market:\n{_esc(_error_human(e))}', _make_kb([[('◀️ К лотам', 'lzt_lots:0:all')]]))
        return
    if not cats:
        cats = [{'category_id': cid, 'category_title': title, 'category_name': slug} for slug, title, cid in LZT_CATEGORIES]
    else:
        cats = [
            c for c in cats
            if str(c.get('category_id') or c.get('id') or '') != '24'
            and 'telegram' not in str(c.get('category_name') or c.get('category_url') or c.get('category_title') or '').lower()
        ]
    per_page = 12
    total = len(cats)
    pages = max(1, (total + per_page - 1) // per_page)
    page = max(0, min(page, pages - 1))
    chunk = cats[page * per_page:(page + 1) * per_page]

    lines = [f"📦 <b>Категории LZT Market ({total})</b>", '']
    for c in chunk:
        cid = c.get('category_id') or c.get('id') or '-'
        ctitle = c.get('category_title') or c.get('title') or c.get('category_name') or '-'
        cslug = c.get('category_name') or c.get('category_url') or ''
        lines.append(f"• <b>{_esc(ctitle)}</b> (<code>{_esc(cslug or cid)}</code>)")

    rows: List[List[Tuple[str, str]]] = []
    nav = []
    if page > 0:
        nav.append(('◀️', f'lzt_cats:{page - 1}'))
    if pages > 1:
        nav.append((f'{page + 1}/{pages}', f'lzt_cats:{page}'))
    if page + 1 < pages:
        nav.append(('▶️', f'lzt_cats:{page + 1}'))
    if nav:
        rows.append(nav)
    rows.append([('🔄 Обновить', 'lzt_cats_rf'), ('◀️ К лотам', 'lzt_lots:0:all')])
    _tg_edit(chat_id, message_id, '\n'.join(lines), _make_kb(rows))


def _menu_stats(chat_id, message_id=None) -> None:
    st = _load_stats()
    rev = float(st.get('total_revenue_rub') or 0.0)
    cost = float(st.get('total_cost_rub') or 0.0)
    profit = rev - cost
    lines = [
        "📊 <b>Статистика Auto LZT</b>",
        "",
        f"• Выполнено заказов: <b>{int(st.get('total_orders') or 0)}</b>",
        f"• Ошибок / возвратов: <b>{int(st.get('total_failed') or 0)}</b>",
        f"• Выдано аккаунтов: <b>{int(st.get('total_qty') or 0)}</b>",
        f"• Выручка (FunPay): <b>{_fmt_rub(rev)}</b>",
        f"• Закупка (LZT): <b>{_fmt_rub(cost)}</b>",
        f"• Чистая прибыль: <b>{_fmt_rub(profit)}</b>",
    ]
    if st.get('last_order_at'):
        lines.append(f"• Последний заказ: <b>{_esc(st['last_order_at'])}</b>")

    items = st.get('items') or {}
    if items:
        lines.extend(['', '<b>Топ позиций:</b>'])
        top = sorted(items.values(), key=lambda x: int(x.get('orders') or 0), reverse=True)[:5]
        for r in top:
            lines.append(f"• {_esc(str(r.get('title') or '-')[:35])} - {int(r.get('orders') or 0)} зак. ({_fmt_rub(r.get('revenue_rub'))})")

    kb = _make_kb([
        [('🔄 Обновить', 'lzt_stats'), ('🧹 Сбросить статистику', 'lzt_stats_rst')],
        [('◀️ Назад', 'lzt_main')],
    ])
    _tg_edit(chat_id, message_id, '\n'.join(lines), kb)



def _set_wait(chat_id, action: str, prompt: str, back_cb: str = 'lzt_main', extra: Optional[Dict[str, Any]] = None) -> None:
    st: Dict[str, Any] = {'action': action, 'back_cb': back_cb, 'ts': time.time()}
    if extra:
        st.update(extra)
    _waiting[int(chat_id)] = st
    _tg_send(chat_id, prompt, _make_kb([[('❌ Отмена', 'lzt_cancel')]]))


def _bulk_toggle_lots_worker(chat_id, message_id, active: bool) -> None:
    ids = _bulk_lot_ids()
    ok = 0
    fail = 0
    for lid in ids:
        if _set_lot_active(lid, active):
            ok += 1
        else:
            fail += 1
    label = 'включено' if active else 'выключено'
    _menu_lot_settings(chat_id, message_id, 0, 'all', f'✅ Массово {label}: {ok} шт.' + (f' (ошибок: {fail})' if fail else ''))


def _cb_router(call) -> None:
    global admin_chat_id
    uid = getattr(getattr(call, 'from_user', None), 'id', None)
    if not _is_authorized(uid):
        try:
            bot.answer_callback_query(call.id, '⛔ Нет доступа', show_alert=True)
        except Exception:
            pass
        return
    cid = call.message.chat.id
    mid = call.message.message_id
    admin_chat_id = cid
    data = str(call.data or '')

    def _ans(text: str = '', alert: bool = False) -> None:
        try:
            bot.answer_callback_query(call.id, text[:190] if text else None, show_alert=alert)
        except Exception:
            pass

    if data == 'lzt_cancel':
        st = _waiting.pop(int(cid), None)
        _ans('Отменено')
        back = str((st or {}).get('back_cb') or 'lzt_main')
        if back.startswith('lzt_ld:'):
            _menu_lot_detail(cid, mid, back.split(':', 1)[1])
        elif back.startswith('lzt_las:'):
            _menu_lot_after_sale(cid, mid, back.split(':', 1)[1])
        elif back.startswith('lzt_lfpa:'):
            _menu_lot_fp_amount(cid, mid, back.split(':', 1)[1])
        elif back.startswith('lzt_db_v:'):
            _menu_database_detail(cid, mid, back.split(':', 1)[1])
        elif back.startswith('lzt_lm:'):
            _menu_lot_buyer_messages(cid, mid, back.split(':', 1)[1])
        elif back == 'lzt_account':
            _menu_account(cid, mid)
        elif back == 'lzt_dbs:0':
            _menu_databases(cid, mid, 0)
        elif back == 'lzt_lots:0:all':
            _menu_lot_settings(cid, mid, 0, 'all')
        elif back == 'lzt_maint':
            _menu_maintenance(cid, mid)
        elif back == 'lzt_backups':
            _menu_backups(cid, mid)
        elif back == 'lzt_msgs':
            _menu_buyer_messages(cid, mid)
        elif back == 'lzt_notif':
            _menu_notifications(cid, mid)
        elif back == 'lzt_safety':
            _menu_safety(cid, mid)
        elif back == 'lzt_upd_menu':
            _plugin_update_menu(cid, mid)
        else:
            _menu_main(cid, mid)
        return

    if data == 'lzt_home':
        _ans()
        _plugin_home(cid, mid)
        return
    if data == 'lzt_info':
        _ans()
        _plugin_info(cid, mid)
        return
    if data == 'lzt_upd_menu':
        _ans()
        _plugin_update_menu(cid, mid)
        return
    if data == 'lzt_upd_local':
        _ans()
        _set_wait(cid, 'update_local', '📥 Отправьте файл плагина <b>Auto-LZT.py</b> документом в этот чат:', 'lzt_upd_menu')
        return
    if data == 'lzt_upd_online':
        _ans('Загрузка обновления...')
        threading.Thread(target=_online_update_worker, args=(cid, mid), daemon=True).start()
        return
    if data == 'lzt_del_ask':
        _ans()
        _plugin_delete_confirm(cid, mid)
        return
    if data == 'lzt_del_yes':
        _ans('Удаление...')
        _delete_plugin_from_disk(cid, mid)
        return
    if data == 'lzt_main':
        _ans()
        _menu_main(cid, mid)
        return

    if data == 'lzt_account':
        _ans()
        _menu_account(cid, mid)
        return
    if data == 'lzt_tok_ask':
        _ans()
        _menu_token_confirm(cid, mid)
        return
    if data == 'lzt_tok_input':
        _ans()
        _set_wait(cid, 'set_api_token', '🔑 Отправьте ваш Bearer API-токен LZT Market:', 'lzt_account')
        return
    if data == 'lzt_tok_del':
        cfg_set('api_token', '')
        _reset_api_runtime()
        _log_event('lzt_token_deleted')
        _ans('API-ключ удалён')
        _menu_account(cid, mid, '✅ API-ключ удалён.')
        return
    if data == 'lzt_bal_chk':
        _ans('Проверяю баланс...')
        def _chk():
            try:
                p = _refresh_profile()
                tot = p.get('total_balance') if p.get('total_balance') is not None else p.get('balance')
                _log_event('lzt_balance_checked', user=p.get('username') or '-', balance=tot)
                _menu_account(cid, mid, f"✅ Баланс обновлён: <b>{_fmt_rub(tot)}</b>")
            except Exception as e:
                _log_event('lzt_balance_check_err', level=logging.WARNING, error=_error_human(e))
                _menu_account(cid, mid, f"⚠️ {_esc(_error_human(e))}")
        threading.Thread(target=_chk, daemon=True).start()
        return
    if data == 'lzt_bal_pick':
        _ans()
        _menu_balance_pick(cid, mid)
        return
    if data.startswith('lzt_bal_set:'):
        bid = data.split(':', 1)[1].strip()
        cfg_set('balance_id', '' if bid in ('', '0') else bid)
        _log_event('lzt_balance_selected', balance_id=bid or 'auto')
        try:
            _refresh_profile()
        except Exception:
            pass
        _ans('Баланс выбран')
        _menu_account(cid, mid, '✅ Баланс для покупок обновлён.')
        return
    if data == 'lzt_prx_set':
        _ans()
        _set_wait(
            cid,
            'set_proxy',
            '🛡 Отправьте прокси в формате:\n<code>http://user:pass@ip:port</code>\nили <code>socks5://user:pass@ip:port</code>\nили <code>ip:port:user:pass</code>:',
            'lzt_account',
        )
        return
    if data == 'lzt_prx_del':
        cfg_set('proxy', '')
        _reset_api_runtime()
        _log_event('lzt_proxy_deleted')
        _ans('Прокси удалён')
        _menu_account(cid, mid, '✅ Прокси удалён.')
        return

    if data == 'lzt_pset':
        _ans()
        _menu_plugin_settings(cid, mid)
        return
    if data == 'lzt_toggle_plugin':
        cfg_set('plugin_enabled', not bool(cfg_get('plugin_enabled')))
        _ans()
        _menu_plugin_settings(cid, mid)
        return
    if data == 'lzt_ord_set':
        _ans()
        _menu_order_settings(cid, mid)
        return
    if data == 'lzt_tog_sold':
        cur = str(cfg_get('sold_item_action') or 'wait_seller').strip().lower()
        nxt = 'auto_refund' if cur != 'auto_refund' else 'wait_seller'
        cfg_set('sold_item_action', nxt)
        _log_event('sold_item_action_changed', action=nxt)
        _ans()
        _menu_order_settings(cid, mid)
        return
    if data == 'lzt_tog_autodeact':
        new_val = not _autodeact_enabled()
        cfg_set('auto_lots_by_stock', new_val)
        cfg_set('auto_lots_by_balance', new_val)
        _request_stock_check()
        _ans()
        _menu_order_settings(cid, mid)
        return
    if data.startswith('lzt_tog:'):
        key = data.split(':', 1)[1]
        if key in ('auto_refund_enabled', 'auto_reenable_api_lots', 'buyer_code_commands_enabled', 'buyer_stock_command_enabled'):
            cfg_set(key, not bool(cfg_get(key)))
        _ans()
        _menu_order_settings(cid, mid)
        return

    if data == 'lzt_notif':
        _ans()
        _menu_notifications(cid, mid)
        return
    if data.startswith('lzt_ntog:'):
        key = data.split(':', 1)[1]
        if key in ('notifications_enabled', 'notify_new_order', 'notify_success', 'notify_failure', 'notify_errors', 'notify_low_balance', 'notify_out_of_stock'):
            cfg_set(key, not bool(cfg_get(key)))
        _ans()
        _menu_notifications(cid, mid)
        return
    if data == 'lzt_set_lowbal':
        _ans()
        _set_wait(cid, 'set_low_balance', '💰 Введите порог уведомления о низком балансе в рублях (0 - отключить):', 'lzt_notif')
        return

    if data == 'lzt_safety':
        _ans()
        _menu_safety(cid, mid)
        return
    if data.startswith('lzt_stog:'):
        key = data.split(':', 1)[1]
        if key in ('loss_protection', 'match_by_title'):
            cfg_set(key, not bool(cfg_get(key)))
        _ans()
        _menu_safety(cid, mid)
        return
    if data == 'lzt_set_margin':
        _ans()
        _set_wait(cid, 'set_margin', '📈 Введите минимальную маржу в процентах (например, 10 или 0):', 'lzt_safety')
        return
    if data == 'lzt_set_maxqty':
        _ans()
        _set_wait(cid, 'set_max_qty', '🔢 Введите максимальное количество аккаунтов в одном заказе (1-100):', 'lzt_safety')
        return

    if data == 'lzt_msgs':
        _ans()
        _menu_buyer_messages(cid, mid)
        return
    if data.startswith('lzt_msg_ed:'):
        key = data.split(':', 1)[1]
        if key in BUYER_MESSAGE_LABELS:
            _ans()
            cur = _buyer_messages().get(key, '')
            _set_wait(
                cid,
                'edit_msg',
                f"✏️ Введите новый текст для шаблона «<b>{_esc(BUYER_MESSAGE_LABELS[key])}</b>»:\n\nТекущий:\n<pre>{_esc(cur[:1500])}</pre>",
                'lzt_msgs',
                {'key': key},
            )
        return
    if data == 'lzt_msg_rst':
        cfg_set('buyer_messages', dict(DEFAULT_BUYER_MESSAGES))
        _ans('Шаблоны сброшены')
        _menu_buyer_messages(cid, mid)
        return

    if data.startswith('lzt_lm:'):
        lid = data.split(':', 1)[1]
        _ans()
        _menu_lot_buyer_messages(cid, mid, lid)
        return
    if data.startswith('lzt_lm_ed:'):
        parts = data.split(':', 2)
        if len(parts) == 3 and parts[2] in BUYER_MESSAGE_LABELS:
            lid, key = parts[1], parts[2]
            _ans()
            cur = _lot_buyer_messages(lid).get(key) or _buyer_messages().get(key, '')
            _set_wait(
                cid,
                'edit_lot_msg',
                f"✏️ Введите текст «<b>{_esc(BUYER_MESSAGE_LABELS[key])}</b>» для лота #{_esc(lid)} (отправьте <code>-</code>, чтобы вернуть общий шаблон):\n\nТекущий:\n<pre>{_esc(cur[:1500])}</pre>",
                f'lzt_lm:{lid}',
                {'lot_id': lid, 'key': key},
            )
        return
    if data.startswith('lzt_lm_rst:'):
        lid = data.split(':', 1)[1]
        _reset_lot_buyer_messages(lid)
        _ans('Шаблоны лота сброшены')
        _menu_lot_buyer_messages(cid, mid, lid)
        return

    if data == 'lzt_maint':
        _ans()
        _menu_maintenance(cid, mid)
        return
    if data == 'lzt_backups':
        _ans()
        _menu_backups(cid, mid)
        return
    if data == 'lzt_logs':
        _ans()
        _menu_logs(cid, mid)
        return
    if data == 'lzt_logs_dl':
        if Path(LOG_FILE).exists():
            _ans('Отправляю лог...')
            _send_document(cid, LOG_FILE, '📄 Лог Auto LZT')
        else:
            _ans('Лог-файл пока не создан', alert=True)
        return
    if data == 'lzt_cfg_exp':
        _ans('Создаю бэкап...')
        try:
            out = _create_config_backup('export')
            _send_document(cid, str(out), f'💾 Бэкап Auto LZT ({_now_str()})')
        except Exception as e:
            _tg_send(cid, f'❌ Ошибка экспорта: {_esc(e)}')
        return
    if data == 'lzt_cfg_imp':
        _ans()
        _set_wait(cid, 'import_backup', '📥 Отправьте ZIP-архив бэкапа Auto LZT документом в этот чат:', 'lzt_backups')
        return
    if data == 'lzt_check_st':
        _ans('Проверяю хранилище...')
        rep = _check_restore_storage()
        _tg_edit(cid, mid, '🛠 <b>Проверка хранилища</b>\n\n' + '\n'.join(rep), _make_kb([[('◀️ Назад', 'lzt_maint')]]))
        return
    if data == 'lzt_sync_now':
        _ans('Запущена проверка стока и лотов')
        _request_stock_check()
        threading.Thread(target=_stock_check_once, daemon=True).start()
        return

    if data.startswith('lzt_dbs:'):
        page = int(data.split(':', 1)[1] or 0)
        _ans()
        _menu_databases(cid, mid, page)
        return
    if data == 'lzt_db_new':
        _ans()
        _menu_database_create_source(cid, mid)
        return
    if data == 'lzt_db_nm':
        _ans()
        _set_wait(cid, 'db_create_manual', '📝 Введите название новой ручной базы аккаунтов (2-80 символов):', 'lzt_dbs:0')
        return
    if data == 'lzt_db_nl':
        _ans()
        _set_wait(cid, 'db_create_lzt_name', '🔗 Введите название базы (на следующем шаге укажете ссылку поиска LZT Market):', 'lzt_dbs:0')
        return
    if data.startswith('lzt_db_v:'):
        db_id = data.split(':', 1)[1]
        _ans()
        _menu_database_detail(cid, mid, db_id)
        return
    if data.startswith('lzt_db_add:'):
        db_id = data.split(':', 1)[1]
        _ans()
        _set_wait(cid, 'db_add_items', '➕ Отправьте аккаунты (каждый с новой строки) или прикрепите .txt файл:', f'lzt_db_v:{db_id}', {'database_id': db_id})
        return
    if data.startswith('lzt_db_buy:'):
        db_id = data.split(':', 1)[1]
        _ans()
        _set_wait(cid, 'db_buy_qty', '🛒 Сколько аккаунтов докупить с LZT Market в эту базу (введите число от 1 до 50)?', f'lzt_db_v:{db_id}', {'database_id': db_id})
        return
    if data.startswith('lzt_db_url:'):
        db_id = data.split(':', 1)[1]
        _ans()
        _set_wait(cid, 'db_set_url', '🔗 Отправьте ссылку поиска с lzt.market (или <code>-</code> чтобы отвязать):', f'lzt_db_v:{db_id}', {'database_id': db_id})
        return
    if data.startswith('lzt_db_ls:'):
        parts = data.split(':')
        if len(parts) >= 3:
            _ans()
            _menu_database_items(cid, mid, parts[1], int(parts[2] or 0))
        return
    if data.startswith('lzt_db_exp:'):
        db_id = data.split(':', 1)[1]
        if _send_database_export(cid, db_id):
            _ans('Экспорт отправлен')
        else:
            _ans('База пуста или не найдена', alert=True)
        return
    if data.startswith('lzt_db_ren:'):
        db_id = data.split(':', 1)[1]
        _ans()
        _set_wait(cid, 'db_rename', '✏️ Введите новое название базы:', f'lzt_db_v:{db_id}', {'database_id': db_id})
        return
    if data.startswith('lzt_db_clr:'):
        db_id = data.split(':', 1)[1]
        removed = _clear_database_accounts(db_id)
        _ans(f'Удалено строк: {removed}')
        _menu_database_detail(cid, mid, db_id, f'🧹 База очищена (удалено {removed} шт.).')
        return
    if data.startswith('lzt_db_del:'):
        db_id = data.split(':', 1)[1]
        _ans()
        _menu_database_delete_confirm(cid, mid, db_id)
        return
    if data.startswith('lzt_db_dely:'):
        db_id = data.split(':', 1)[1]
        try:
            _delete_database(db_id)
            _ans('База удалена')
            _menu_databases(cid, mid, 0)
        except Exception as e:
            _ans(str(e)[:180], alert=True)
            _menu_database_detail(cid, mid, db_id, f'⚠️ {_esc(e)}')
        return

    if data.startswith('lzt_lots:'):
        parts = data.split(':')
        page = int(parts[1] or 0) if len(parts) > 1 else 0
        section = parts[2] if len(parts) > 2 else 'all'
        _ans()
        _menu_lot_settings(cid, mid, page, section)
        return
    if data == 'lzt_lots_find':
        _ans()
        _set_wait(
            cid,
            'discover_lots_cats',
            '🔍 Введите ID категорий или подкатегорий FunPay через пробел или запятую (можно вставить ссылки вида <code>https://funpay.com/lots/89/</code>):',
            'lzt_lots:0:all',
        )
        return
    if data == 'lzt_lot_add':
        _ans()
        _set_wait(
            cid,
            'add_lot',
            '➕ Отправьте один или несколько LOT ID или ссылок на лоты FunPay (через пробел или с новой строки):',
            'lzt_lots:0:all',
        )
        return
    if data == 'lzt_lot_gen':
        _ans()
        _menu_lot_general(cid, mid)
        return
    if data == 'lzt_bulk_on':
        _ans('Включаю лоты...')
        threading.Thread(target=_bulk_toggle_lots_worker, args=(cid, mid, True), daemon=True).start()
        return
    if data == 'lzt_bulk_off':
        _ans('Выключаю лоты...')
        threading.Thread(target=_bulk_toggle_lots_worker, args=(cid, mid, False), daemon=True).start()
        return
    if data == 'lzt_bulk_clr':
        cnt = _bulk_forget_lots(_bulk_lot_ids())
        _ans(f'Убрано лотов: {cnt}')
        _menu_lot_settings(cid, mid, 0, 'all', f'🧹 Убрано лотов из плагина: {cnt}.')
        return

    if data.startswith('lzt_ld:'):
        lid = data.split(':', 1)[1]
        _ans()
        _menu_lot_detail(cid, mid, lid)
        return
    if data.startswith('lzt_l_tog:'):
        lid = data.split(':', 1)[1]
        cached = next((x for x in _cached_funpay_lots() if str(x.get('lot_id')) == lid), None)
        with _bindings_lock:
            b = _bindings.get(lid)
        if not isinstance(b, dict):
            _ans('Сначала привяжите источник', alert=True)
            return
        cur_on = bool(b.get('enabled', True)) and (bool(cached.get('active', True)) if cached else True)
        target_active = not cur_on
        _ans('Включаю лот на FunPay...' if target_active else 'Выключаю лот на FunPay...')
        def _tog_worker():
            ok_fp, err_fp = _set_lot_active_verbose(lid, target_active)
            if ok_fp:
                with _bindings_lock:
                    if lid in _bindings:
                        _bindings[lid]['enabled'] = target_active
                        _save_bindings()
                if target_active:
                    _auto_disabled.pop(lid, None)
                    _save_auto_disabled()
                _log_event('lot_toggled', lot_id=lid, active=target_active, ok=True)
                msg_ok = '✅ Лот включён на FunPay.' if target_active else '🔴 Лот выключен на FunPay.'
                _menu_lot_detail(cid, mid, lid, msg_ok)
            else:
                _log_event('lot_toggled', level=logging.WARNING, lot_id=lid, active=target_active, ok=False, error=err_fp)
                _menu_lot_detail(cid, mid, lid, f'⚠️ Не удалось изменить статус лота на FunPay: {_esc(err_fp or "ошибка")}')
        threading.Thread(target=_tog_worker, daemon=True).start()
        return
    if data.startswith('lzt_lt:'):
        lid = data.split(':', 1)[1]
        _ans()
        _menu_lot_type_pick(cid, mid, lid)
        return
    if data.startswith('lzt_lsurl:'):
        lid = data.split(':', 1)[1]
        _ans()
        _set_wait(
            cid,
            'set_lzt_search_url',
            f'🔗 Отправьте ссылку поиска с <b>lzt.market</b> для лота #{_esc(lid)}\n(например: <code>https://lzt.market/steam/?pmax=150&amp;origin[]=autoreg</code>):',
            f'lzt_ld:{lid}',
            {'lot_id': lid},
        )
        return
    if data.startswith('lzt_lcat:'):
        parts = data.split(':')
        lid = parts[1]
        page = int(parts[2] or 0) if len(parts) > 2 else 0
        _ans()
        _menu_lot_category_pick(cid, mid, lid, page)
        return
    if data.startswith('lzt_lcat_s:'):
        parts = data.split(':', 2)
        lid, slug = parts[1], parts[2]
        cat_name = LZT_CATEGORY_MAP.get(slug, (slug.title(), 0))[0]
        _ans('Сохраняю привязку...')
        _, rep = _configure_lot_binding(lid, {'service_type': 'category', 'category_slug': slug, 'product_title': cat_name})
        _menu_lot_detail(cid, mid, lid, f'✅ Привязана категория «{_esc(cat_name)}»\n{rep}')
        return
    if data.startswith('lzt_lorig:'):
        lid = data.split(':', 1)[1]
        _ans()
        _menu_lot_origin_pick(cid, mid, lid)
        return
    if data.startswith('lzt_lorig_s:'):
        parts = data.split(':', 2)
        lid, orig = parts[1], parts[2]
        if orig in LZT_ORIGINS:
            with _bindings_lock:
                if lid in _bindings:
                    _bindings[lid]['origin'] = orig
                    _save_bindings()
            _request_stock_check()
        _ans('Происхождение обновлено')
        _menu_lot_detail(cid, mid, lid)
        return
    if data.startswith('lzt_litem:'):
        lid = data.split(':', 1)[1]
        _ans()
        _set_wait(
            cid,
            'set_lzt_item_id',
            f'🆔 Отправьте ID товара или ссылку на конкретный аккаунт LZT Market (например: <code>https://lzt.market/123456789/</code>) для лота #{_esc(lid)}:',
            f'lzt_ld:{lid}',
            {'lot_id': lid},
        )
        return
    if data.startswith('lzt_ldb:'):
        parts = data.split(':')
        lid = parts[1]
        page = int(parts[2] or 0) if len(parts) > 2 else 0
        _ans()
        _menu_lot_database_pick(cid, mid, lid, page)
        return
    if data.startswith('lzt_ldb_s:'):
        parts = data.split(':', 2)
        lid, db_id = parts[1], parts[2]
        db = _database_by_id(db_id)
        if not db:
            _ans('База не найдена', alert=True)
            return
        _ans('Привязываю базу...')
        _, rep = _configure_lot_binding(lid, {'service_type': 'database', 'database_id': db_id, 'product_title': db['name']})
        _menu_lot_detail(cid, mid, lid, f'✅ Привязана база «{_esc(db["name"])}»\n{rep}')
        return
    if data.startswith('lzt_lmaxp:'):
        lid = data.split(':', 1)[1]
        _ans()
        _set_wait(cid, 'set_lot_max_price', f'💰 Введите максимальную цену закупки на LZT Market в рублях для лота #{_esc(lid)} (0 - без лимита):', f'lzt_ld:{lid}', {'lot_id': lid})
        return
    if data.startswith('lzt_lqty:'):
        lid = data.split(':', 1)[1]
        _ans()
        _set_wait(cid, 'set_lot_qty', f'🔢 Введите сколько аккаунтов выдавать за 1 единицу заказа для лота #{_esc(lid)} (например, 1):', f'lzt_ld:{lid}', {'lot_id': lid})
        return
    if data.startswith('lzt_ltag:'):
        lid = data.split(':', 1)[1]
        with _bindings_lock:
            b = _bindings.get(lid)
        if not b:
            _ans('Сначала выберите источник', alert=True)
            return
        _ans('Вписываю тег...')
        rep = _apply_lot_sync(lid, b)
        _menu_lot_detail(cid, mid, lid, rep)
        return
    if data.startswith('lzt_lfpa:'):
        lid = data.split(':', 1)[1]
        _ans()
        _menu_lot_fp_amount(cid, mid, lid)
        return
    if data.startswith('lzt_lfpa_s:'):
        parts = data.split(':', 2)
        if len(parts) == 3 and parts[2] in ('off', 'by_stock'):
            lid, mode = parts[1], parts[2]
            with _bindings_lock:
                if lid in _bindings:
                    _bindings[lid]['fp_amount_mode'] = mode
                    _save_bindings()
                    b_cur = _normalize_binding(_bindings[lid])
                else:
                    b_cur = None
            _log_event('lot_fp_amount_mode_changed', lot_id=lid, mode=mode)
            _ans('Обновляю...' if mode == 'by_stock' else 'Сохранено')
            if mode == 'by_stock' and b_cur:
                def _sync_w():
                    ok_a, amt, err_a = _sync_lot_fp_amount(lid, b_cur)
                    note = f'✅ Наличие на FunPay выставлено по стоку: <b>{amt} шт.</b>' if ok_a else f'⚠️ Режим включён, но FunPay вернул: {_esc(err_a or "ошибка")}'
                    _menu_lot_detail(cid, mid, lid, note)
                threading.Thread(target=_sync_w, daemon=True).start()
            else:
                _menu_lot_detail(cid, mid, lid, '✅ Автоизменение количества на FunPay отключено.')
        return
    if data.startswith('lzt_lfpa_fix:'):
        lid = data.split(':', 1)[1]
        _ans()
        _set_wait(
            cid,
            'set_lot_fp_amount',
            f'🔢 Какое количество товара (amount) автоматически поддерживать на FunPay для лота #{_esc(lid)}? Введите число от 1 до 9999:',
            f'lzt_lfpa:{lid}',
            {'lot_id': lid},
        )
        return
    if data.startswith('lzt_las:'):
        lid = data.split(':', 1)[1]
        _ans()
        _menu_lot_after_sale(cid, mid, lid)
        return
    if data.startswith('lzt_las_s:'):
        parts = data.split(':', 2)
        if len(parts) == 3 and parts[2] in ('keep', 'delete_after'):
            lid, mode = parts[1], parts[2]
            with _bindings_lock:
                if lid in _bindings:
                    _bindings[lid]['after_sale_mode'] = mode
                    _bindings[lid]['after_sale_count'] = 0
                    _save_bindings()
            _log_event('lot_after_sale_changed', lot_id=lid, mode=mode)
            _ans('Сохранено')
            _menu_lot_detail(cid, mid, lid, f'✅ Режим после выдачи обновлён.')
        return
    if data.startswith('lzt_las_cnt:'):
        lid = data.split(':', 1)[1]
        _ans()
        _set_wait(
            cid,
            'set_lot_after_sale_limit',
            f'🔢 Через сколько выданных аккаунтов удалить лот #{_esc(lid)} с FunPay? Введите число (от 1 до 10000):',
            f'lzt_las:{lid}',
            {'lot_id': lid},
        )
        return
    if data.startswith('lzt_ldel:'):
        lid = data.split(':', 1)[1]
        _ans()
        _menu_lot_delete_menu(cid, mid, lid)
        return
    if data.startswith('lzt_ldel_pl:'):
        lid = data.split(':', 1)[1]
        _remove_lot_from_plugin(lid)
        _ans('Лот удалён из плагина')
        _menu_lot_settings(cid, mid, 0, 'all', f'✅ Лот #{_esc(lid)} удалён из плагина.')
        return
    if data.startswith('lzt_ldel_fp:'):
        lid = data.split(':', 1)[1]
        _ans()
        _menu_lot_delete_fp_confirm(cid, mid, lid)
        return
    if data.startswith('lzt_ldel_fpy:'):
        lid = data.split(':', 1)[1]
        _ans('Удаляю с FunPay...')
        ok_fp = _delete_lot_fp(lid)
        _remove_lot_from_plugin(lid)
        _log_event('lot_deleted_fp', lot_id=lid, ok_fp=ok_fp)
        msg = f'✅ Лот #{_esc(lid)} удалён из плагина и с FunPay.' if ok_fp else f'⚠️ Лот #{_esc(lid)} удалён из плагина, но FunPay не подтвердил удаление.'
        _menu_lot_settings(cid, mid, 0, 'all', msg)
        return

    if data.startswith('lzt_cats:'):
        page = int(data.split(':', 1)[1] or 0)
        _ans()
        _menu_categories(cid, mid, page)
        return
    if data == 'lzt_cats_rf':
        _ans('Обновляю категории...')
        def _rf():
            try:
                _get_categories_cached(force=True)
            except Exception:
                pass
            _menu_categories(cid, mid, 0)
        threading.Thread(target=_rf, daemon=True).start()
        return

    if data == 'lzt_stats':
        _ans()
        _menu_stats(cid, mid)
        return
    if data == 'lzt_stats_rst':
        with _stats_lock:
            save_json(STATS_FILE, dict(DEFAULT_STATS))
        _ans('Статистика сброшена')
        _menu_stats(cid, mid)
        return

    if data.startswith('lzt_ord_retry:'):
        oid = data.split(':', 1)[1]
        with _orders_lock:
            od = _pending.get(oid)
        if not od:
            _ans('Заказ уже завершён', alert=True)
            return
        _ans('Повторяю заказ...')
        threading.Thread(target=process_order, args=(oid, True), daemon=True).start()
        _tg_edit(cid, mid, f'🔄 Повторное выполнение заказа <b>#{_esc(oid)}</b> запущено.')
        return
    if data.startswith('lzt_ord_done:'):
        oid = data.split(':', 1)[1]
        od = _finish_order(oid, 'MANUAL_DONE', 0.0)
        if od:
            _ans('Отмечено выполненным')
            _tg_edit(cid, mid, f'✅ Заказ <b>#{_esc(oid)}</b> отмечен выполненным вручную.')
        else:
            _ans('Заказ уже обработан', alert=True)
        return
    if data.startswith('lzt_ord_refund:'):
        oid = data.split(':', 1)[1]
        if _try_refund(oid):
            od = _finish_order(oid, 'REFUNDED', 0.0)
            if od:
                _fp_send(od.get('chat_id'), _buyer_message('refund', lot_id=od.get('lot_id'), order_id=oid, product_title=od.get('product_title', '')), od.get('buyer'))
            _ans('Возврат выполнен')
            _tg_edit(cid, mid, f'💸 По заказу <b>#{_esc(oid)}</b> выполнен возврат средств.')
        else:
            _ans('Не удалось выполнить возврат на FunPay', alert=True)
        return

    _ans()


def _text_handler(message) -> None:
    cid = message.chat.id
    st = _waiting.get(int(cid))
    if not st:
        return
    action = str(st.get('action') or '')
    text = str(getattr(message, 'text', '') or '').strip()
    if not text:
        return

    if action == 'set_api_token':
        _waiting.pop(int(cid), None)
        _delete_user_message(message)
        cfg_set('api_token', text)
        _reset_api_runtime()
        try:
            prof = _refresh_profile()
            _log_event('lzt_token_saved', user=prof.get('username') or '-', balance=prof.get('total_balance', prof.get('balance')))
            _menu_account(cid, None, f"✅ API-ключ сохранён! Профиль: <b>{_esc(prof.get('username') or '-')}</b>, баланс: <b>{_fmt_rub(prof.get('total_balance', prof.get('balance')))}</b>")
        except Exception as e:
            _log_event('lzt_token_saved_check_err', level=logging.WARNING, error=_error_human(e))
            _menu_account(cid, None, f"⚠️ Ключ сохранён, но проверка вернула ошибку: {_esc(_error_human(e))}")
        return

    if action == 'set_proxy':
        _waiting.pop(int(cid), None)
        _delete_user_message(message)
        norm = _normalize_proxy_url(text)
        cfg_set('proxy', norm)
        _reset_api_runtime()
        _log_event('lzt_proxy_saved', proxy=_mask_proxy_url(norm))
        _menu_account(cid, None, f'✅ Прокси сохранён: <b>{_esc(_mask_proxy_url(norm))}</b>')
        return

    if action == 'set_low_balance':
        _waiting.pop(int(cid), None)
        val = max(0.0, _parse_price(text))
        cfg_set('low_balance_threshold_rub', round(val, 2))
        _menu_notifications(cid, None)
        return

    if action == 'set_margin':
        _waiting.pop(int(cid), None)
        val = max(0.0, min(500.0, _parse_price(text)))
        cfg_set('loss_min_margin_percent', round(val, 2))
        _menu_safety(cid, None)
        return

    if action == 'set_max_qty':
        _waiting.pop(int(cid), None)
        try:
            val = max(1, min(100, int(text)))
        except Exception:
            val = 20
        cfg_set('max_order_qty', val)
        _menu_safety(cid, None)
        return

    if action == 'edit_msg':
        _waiting.pop(int(cid), None)
        key = str(st.get('key') or '')
        if key in BUYER_MESSAGE_LABELS:
            msgs = _buyer_messages()
            msgs[key] = text
            cfg_set('buyer_messages', msgs)
        _menu_buyer_messages(cid, None)
        return

    if action == 'edit_lot_msg':
        _waiting.pop(int(cid), None)
        lid = str(st.get('lot_id') or '')
        key = str(st.get('key') or '')
        if lid and key in BUYER_MESSAGE_LABELS:
            _set_lot_buyer_message(lid, key, None if text == '-' else text)
        _menu_lot_buyer_messages(cid, None, lid)
        return

    if action == 'db_create_manual':
        _waiting.pop(int(cid), None)
        try:
            db = _create_database(text)
            _menu_database_detail(cid, None, db['id'], '✅ База создана.')
        except Exception as e:
            _tg_send(cid, f'⚠️ {_esc(e)}', _make_kb([[('◀️ К базам', 'lzt_dbs:0')]]))
        return

    if action == 'db_create_lzt_name':
        try:
            clean = _validate_database_name(text)
        except Exception as e:
            _tg_send(cid, f'⚠️ {_esc(e)}', _make_kb([[('❌ Отмена', 'lzt_cancel')]]))
            return
        _set_wait(
            cid,
            'db_create_lzt_url',
            f'🔗 База «<b>{_esc(clean)}</b>». Теперь отправьте ссылку поиска с <b>lzt.market</b>:',
            'lzt_dbs:0',
            {'db_name': clean},
        )
        return

    if action == 'db_create_lzt_url':
        _waiting.pop(int(cid), None)
        name = str(st.get('db_name') or 'База LZT')
        try:
            _parse_lzt_search_url(text)
            db = _create_database(name, search_url=text, product_title='Поиск LZT Market')
            _menu_database_detail(cid, None, db['id'], '✅ База с привязкой к поиску LZT создана.')
        except Exception as e:
            _tg_send(cid, f'⚠️ {_esc(e)}', _make_kb([[('◀️ К базам', 'lzt_dbs:0')]]))
        return

    if action == 'db_add_items':
        _waiting.pop(int(cid), None)
        db_id = str(st.get('database_id') or '')
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        try:
            res = _import_database_items(db_id, lines, source='manual_text')
            _request_stock_check()
            _menu_database_detail(cid, None, db_id, f"✅ Добавлено: <b>{res['added']}</b> (пропущено дублей: {res['skipped']}).")
        except Exception as e:
            _menu_database_detail(cid, None, db_id, f'⚠️ {_esc(e)}')
        return

    if action == 'db_buy_qty':
        _waiting.pop(int(cid), None)
        db_id = str(st.get('database_id') or '')
        try:
            qty = max(1, min(50, int(text)))
        except Exception:
            _menu_database_detail(cid, None, db_id, '⚠️ Введите целое число от 1 до 50.')
            return
        _tg_send(cid, f'⏳ Закупаю {qty} шт. с LZT Market в базу...')
        def _buy_worker():
            try:
                res = _replenish_database_from_lzt(db_id, qty)
                _request_stock_check()
                _menu_database_detail(
                    cid,
                    None,
                    db_id,
                    f"✅ Куплено: <b>{res['bought']}/{res['requested']}</b> · Добавлено: <b>{res['added']}</b> · Потрачено: <b>{_fmt_rub(res['cost_rub'])}</b>",
                )
            except Exception as e:
                _menu_database_detail(cid, None, db_id, f'⚠️ {_esc(_error_human(e))}')
        threading.Thread(target=_buy_worker, daemon=True).start()
        return

    if action == 'db_set_url':
        _waiting.pop(int(cid), None)
        db_id = str(st.get('database_id') or '')
        try:
            new_url = '' if text == '-' else text
            if new_url:
                _parse_lzt_search_url(new_url)
            with _database_lock:
                meta = _load_databases_meta()
                for item in meta['databases']:
                    if str(item.get('id')) == db_id:
                        item['search_url'] = new_url
                        item['updated_at'] = _now_str()
                        break
                _save_databases_meta(meta)
            _menu_database_detail(cid, None, db_id, '✅ Ссылка поиска LZT обновлена.' if new_url else '✅ Ссылка поиска LZT отвязана.')
        except Exception as e:
            _menu_database_detail(cid, None, db_id, f'⚠️ {_esc(e)}')
        return

    if action == 'db_rename':
        _waiting.pop(int(cid), None)
        db_id = str(st.get('database_id') or '')
        try:
            _rename_database(db_id, text)
            _menu_database_detail(cid, None, db_id, '✅ База переименована.')
        except Exception as e:
            _menu_database_detail(cid, None, db_id, f'⚠️ {_esc(e)}')
        return

    if action == 'discover_lots_cats':
        _waiting.pop(int(cid), None)
        cat_ids = _parse_category_ids(text)
        if not cat_ids:
            _tg_send(cid, '⚠️ Не удалось распознать ID категорий FunPay.', _make_kb([[('◀️ К лотам', 'lzt_lots:0:all')]]))
            return
        _tg_send(cid, f'⏳ Ищу ваши лоты в категориях: {", ".join(str(c) for c in cat_ids)}...')
        def _disc():
            try:
                rep = _discover_funpay_lots(category_ids=cat_ids)
                _log_event('lots_discovered', categories=','.join(str(c) for c in cat_ids), matched=rep.get('matched', 0), total=rep.get('found', 0))
                _menu_lot_settings(cid, None, 0, 'all', f"✅ Найдено лотов в категориях: <b>{rep.get('matched', 0)}</b> (всего в списке: {rep.get('found', 0)}).")
            except Exception as e:
                _log_event('lots_discover_err', level=logging.WARNING, error=str(e)[:150])
                _menu_lot_settings(cid, None, 0, 'all', f'⚠️ Ошибка поиска лотов: {_esc(e)}')
        threading.Thread(target=_disc, daemon=True).start()
        return

    if action == 'add_lot':
        _waiting.pop(int(cid), None)
        ids = _parse_lot_ids(text)
        if not ids:
            _tg_send(cid, '⚠️ Не удалось распознать ни одного LOT ID.', _make_kb([[('◀️ К лотам', 'lzt_lots:0:all')]]))
            return
        added = []
        for lid in ids:
            _set_lot_ignored(lid, False)
            try:
                _validate_funpay_lot(lid)
            except Exception:
                _cache_funpay_lot({'lot_id': lid, 'title': f'LOT {lid}', 'active': True})
            added.append(lid)
        _log_event('lot_added', lot_ids=','.join(added), count=len(added))
        _tg_send(cid, f'✅ Добавлено лотов: {len(added)}.')
        if len(added) == 1:
            with _bindings_lock:
                has_b = added[0] in _bindings
            if not has_b:
                _menu_lot_type_pick(cid, None, added[0])
                return
            _menu_lot_detail(cid, None, added[0])
            return
        _menu_lot_settings(cid, None, 0, 'all')
        return

    if action == 'set_lzt_search_url':
        _waiting.pop(int(cid), None)
        lid = str(st.get('lot_id') or '')
        try:
            path, _ = _parse_lzt_search_url(text)
            slug = path.strip('/').split('/')[0] if path.strip('/') else ''
            cat_title = LZT_CATEGORY_MAP.get(slug, (slug.title() if slug else 'Аккаунт', 0))[0]
            _, rep = _configure_lot_binding(lid, {'service_type': 'search_url', 'search_url': text, 'product_title': cat_title})
            _menu_lot_detail(cid, None, lid, f'✅ Ссылка поиска LZT привязана.\n{rep}')
        except Exception as e:
            _menu_lot_detail(cid, None, lid, f'⚠️ {_esc(e)}')
        return

    if action == 'set_lzt_item_id':
        _waiting.pop(int(cid), None)
        lid = str(st.get('lot_id') or '')
        iid = _parse_lzt_item_id(text)
        if iid <= 0:
            _menu_lot_detail(cid, None, lid, '⚠️ Не удалось распознать ID товара LZT Market.')
            return
        title = 'Аккаунт'
        client = _get_client()
        if client:
            try:
                it = client.get_item(iid)
                if it.get('title') or it.get('title_en'):
                    title = _sanitize_buyer_text(str(it.get('title') or it.get('title_en'))[:100]) or 'Аккаунт'
            except Exception:
                pass
        _, rep = _configure_lot_binding(lid, {'service_type': 'item_id', 'item_id': iid, 'product_title': title, 'qty_per_unit': 1})
        _menu_lot_detail(cid, None, lid, f'✅ Привязан товар LZT #{iid}.\n{rep}')
        return

    if action == 'set_lot_fp_amount':
        _waiting.pop(int(cid), None)
        lid = str(st.get('lot_id') or '')
        try:
            val = max(1, min(9999, int(text)))
        except Exception:
            _menu_lot_fp_amount(cid, None, lid)
            return
        with _bindings_lock:
            if lid in _bindings:
                _bindings[lid]['fp_amount_mode'] = 'fixed'
                _bindings[lid]['fp_amount_value'] = val
                _save_bindings()
                b_cur = _normalize_binding(_bindings[lid])
            else:
                b_cur = None
        _log_event('lot_fp_amount_mode_changed', lot_id=lid, mode='fixed', value=val)
        if b_cur:
            def _sync_fix():
                ok_a, amt, err_a = _sync_lot_fp_amount(lid, b_cur)
                note = f'✅ На FunPay выставлено количество: <b>{amt} шт.</b> (будет поддерживаться автоматически).' if ok_a else f'⚠️ Сохранено ({val} шт.), но обновить на FunPay сейчас не удалось: {_esc(err_a)}'
                _menu_lot_detail(cid, None, lid, note)
            threading.Thread(target=_sync_fix, daemon=True).start()
        else:
            _menu_lot_detail(cid, None, lid)
        return

    if action == 'set_lot_after_sale_limit':
        _waiting.pop(int(cid), None)
        lid = str(st.get('lot_id') or '')
        try:
            lim = max(1, min(10000, int(text)))
        except Exception:
            _menu_lot_after_sale(cid, None, lid)
            return
        with _bindings_lock:
            if lid in _bindings:
                _bindings[lid]['after_sale_mode'] = 'by_count'
                _bindings[lid]['after_sale_limit'] = lim
                _bindings[lid]['after_sale_count'] = 0
                _save_bindings()
        _log_event('lot_after_sale_changed', lot_id=lid, mode='by_count', limit=lim)
        _menu_lot_detail(cid, None, lid, f'✅ Лот будет удалён после выдачи <b>{lim} шт.</b>')
        return

    if action == 'set_lot_max_price':
        _waiting.pop(int(cid), None)
        lid = str(st.get('lot_id') or '')
        val = max(0.0, _parse_price(text))
        with _bindings_lock:
            if lid in _bindings:
                _bindings[lid]['max_price'] = round(val, 2)
                _save_bindings()
        _request_stock_check()
        _menu_lot_detail(cid, None, lid, f"✅ Макс. цена закупки: <b>{_fmt_rub(val) if val > 0 else 'без лимита'}</b>")
        return

    if action == 'set_lot_qty':
        _waiting.pop(int(cid), None)
        lid = str(st.get('lot_id') or '')
        try:
            qty = max(1, min(100, int(text)))
        except Exception:
            _menu_lot_detail(cid, None, lid, '⚠️ Введите целое число от 1 до 100.')
            return
        with _bindings_lock:
            if lid in _bindings:
                _bindings[lid]['qty_per_unit'] = qty
                _save_bindings()
        _menu_lot_detail(cid, None, lid, f'✅ Количество за покупку: <b>×{qty}</b>')
        return


def _document_handler(message) -> None:
    cid = message.chat.id
    st = _waiting.get(int(cid))
    if not st:
        return
    action = str(st.get('action') or '')
    if action not in ('update_local', 'import_backup', 'db_add_items'):
        return
    doc = getattr(message, 'document', None)
    if not doc:
        return
    _waiting.pop(int(cid), None)
    fname = str(getattr(doc, 'file_name', '') or 'file')
    try:
        finfo = bot.get_file(doc.file_id)
        raw = bot.download_file(finfo.file_path)
    except Exception as e:
        _tg_send(cid, f'❌ Не удалось скачать файл: {_esc(e)}')
        return

    if action == 'update_local':
        try:
            bname = _install_local_update(raw, fname)
            _tg_send(cid, f'✅ <b>Плагин обновлён!</b>\nБэкап старой версии: <code>{_esc(bname)}</code>\nПерезапустите FunPay Cardinal.')
        except Exception as e:
            _tg_send(cid, f'❌ Ошибка обновления: {_esc(e)}', _make_kb([[('◀️ Назад', 'lzt_upd_menu')]]))
        return

    if action == 'import_backup':
        tmp = Path(BACKUPS_DIR) / f'import-{int(time.time() * 1000)}.zip'
        try:
            tmp.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_bytes(raw)
            res = _restore_backup_archive(tmp)
            _tg_send(cid, f"✅ Импорт выполнен (файлов: {res['restored']}). Бэкап до импорта: <code>{_esc(res['pre_backup'])}</code>")
            _menu_maintenance(cid, None)
        except Exception as e:
            _tg_send(cid, f'❌ Ошибка импорта бэкапа: {_esc(e)}', _make_kb([[('◀️ Назад', 'lzt_maint')]]))
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except Exception:
                pass
        return

    if action == 'db_add_items':
        db_id = str(st.get('database_id') or '')
        try:
            content = raw.decode('utf-8', errors='replace')
            lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
            res = _import_database_items(db_id, lines, source='file_txt')
            _request_stock_check()
            _menu_database_detail(cid, None, db_id, f"✅ Импортировано из файла: <b>{res['added']}</b> (дублей: {res['skipped']}).")
        except Exception as e:
            _menu_database_detail(cid, None, db_id, f'⚠️ {_esc(e)}')
        return


def _waiting_message_handler(message) -> None:
    if getattr(message, 'document', None) is not None:
        _document_handler(message)
    else:
        _text_handler(message)


def _register_telegram_handlers() -> None:
    global _telegram_handlers_target
    if bot is None:
        return
    if _telegram_handlers_target is bot:
        return
    _telegram_handlers_target = bot

    @bot.message_handler(commands=['autolzt_thc'])
    def _cmd_autolzt(message):
        global admin_chat_id
        if not _is_authorized(getattr(getattr(message, 'from_user', None), 'id', None)):
            return
        admin_chat_id = message.chat.id
        _plugin_home(message.chat.id)

    edit_prefix = getattr(_CBT, 'EDIT_PLUGIN', None) if _CBT else None
    sett_prefix = getattr(_CBT, 'PLUGIN_SETTINGS', None) if _CBT else None

    def _is_our_plugin_entry(call) -> bool:
        data = str(getattr(call, 'data', '') or '')
        if not data:
            return False
        if data.startswith('lzt_'):
            return True
        if edit_prefix is not None and data.startswith(f'{edit_prefix}:{UUID}'):
            return True
        if sett_prefix is not None and data.startswith(f'{sett_prefix}:{UUID}'):
            return True
        return False

    @bot.callback_query_handler(func=_is_our_plugin_entry)
    def _on_cb(call):
        data = str(getattr(call, 'data', '') or '')
        if not data.startswith('lzt_'):
            global admin_chat_id
            if not _is_authorized(getattr(getattr(call, 'from_user', None), 'id', None)):
                return
            admin_chat_id = call.message.chat.id
            try:
                bot.answer_callback_query(call.id)
            except Exception:
                pass
            _plugin_home(call.message.chat.id, call.message.message_id)
            return
        _cb_router(call)

    @bot.message_handler(
        content_types=['text', 'document'],
        func=lambda m: int(getattr(getattr(m, 'chat', None), 'id', 0) or 0) in _waiting and _is_authorized(getattr(getattr(m, 'from_user', None), 'id', None)),
    )
    def _on_wait_msg(message):
        _waiting_message_handler(message)

    try:
        cardinal.add_telegram_commands(UUID, [('autolzt_thc', 'Открыть настройки Auto LZT', True)])
    except Exception:
        pass


def _event_worker(kind: str, stop: threading.Event, generation: int) -> None:
    q = _event_queues[kind]
    while not stop.is_set() and generation == _runtime_generation:
        try:
            item = q.get(timeout=1.0)
        except queue.Empty:
            continue
        if item is None:
            q.task_done()
            continue
        key, c_obj, event, extra = item
        try:
            if kind == 'order':
                _handle_new_order_work(c_obj, event, *extra)
            elif kind == 'message':
                _handle_new_message_work(c_obj, event, *extra)
        except Exception as e:
            logger.exception(f'{LP} event_worker({kind}): {e}')
        finally:
            with _event_lock:
                _event_keys.discard(key)
            q.task_done()


def _start_event_workers(stop: threading.Event, generation: int) -> None:
    for kind in ('order', 'message'):
        _event_queues[kind] = queue.Queue(maxsize=500)
        threading.Thread(target=_event_worker, args=(kind, stop, generation), daemon=True, name=f'lzt-ev-{kind}-{generation}').start()


def _enqueue_event(kind: str, c_obj, event, extra: tuple) -> None:
    q = _event_queues.get(kind)
    if q is None:
        return
    if kind == 'order':
        order = getattr(event, 'order', None) or event
        oid = str(getattr(order, 'id', '') or '')
        key = f'order:{oid or id(event)}'
    else:
        msg = getattr(event, 'message', None)
        if msg is None or _is_own_message(msg):
            return
        mid = getattr(msg, 'id', None)
        key = f'msg:{mid or id(event)}'
    with _event_lock:
        if key in _event_keys:
            return
        _event_keys.add(key)
    try:
        q.put_nowait((key, c_obj, event, extra))
    except queue.Full:
        with _event_lock:
            _event_keys.discard(key)


def handle_new_order(cardinal_obj, event, *args) -> None:
    _enqueue_event('order', cardinal_obj, event, args)


def handle_new_message(cardinal_obj, event, *args) -> None:
    _enqueue_event('message', cardinal_obj, event, args)


def _load_all_state() -> None:
    global _config, _bindings, _pending, _processed, _purchased
    _ensure_storage_layout()
    _configure_file_logging()
    _load_lot_cooldown()

    with _config_lock:
        raw_cfg = load_json(CONFIG_FILE, {})
        _config = dict(DEFAULT_CONFIG)
        _config['buyer_messages'] = dict(DEFAULT_BUYER_MESSAGES)
        if isinstance(raw_cfg, dict):
            _config.update({k: v for k, v in raw_cfg.items() if k in DEFAULT_CONFIG})
            msgs = dict(DEFAULT_BUYER_MESSAGES)
            if isinstance(raw_cfg.get('buyer_messages'), dict):
                msgs.update({str(k): str(v) for k, v in raw_cfg['buyer_messages'].items() if k in msgs})
            gh = str(msgs.get('goods_header') or '')
            if (
                'Telegram' in gh
                or 'Guard / почта / Telegram' in gh
                or '• !код - получить код подтверждения' in gh
                or 'напишите: !инфо' in gh and '!инфо_{order_id}' not in gh
            ):
                msgs['goods_header'] = DEFAULT_BUYER_MESSAGES['goods_header']
            _config['buyer_messages'] = msgs
        save_json(CONFIG_FILE, _config)

    with _bindings_lock:
        _bindings = _normalize_bindings(load_json(BINDINGS_FILE, {}))
        save_json(BINDINGS_FILE, _bindings)

    with _orders_lock:
        p = load_json(PENDING_FILE, {})
        _pending = p if isinstance(p, dict) else {}
        pr = load_json(PROCESSED_FILE, {})
        _processed = pr if isinstance(pr, dict) else {}
        _prune_processed_locked()

    with _purchased_lock:
        pu = load_json(PURCHASED_FILE, {})
        _purchased = pu if isinstance(pu, dict) else {}

    ad = load_json(AUTO_DISABLED_FILE, {})
    _auto_disabled.clear()
    if isinstance(ad, dict):
        _auto_disabled.update(ad)

    _load_databases_meta()


def autolzt_pre_init(cardinal_obj) -> None:
    global cardinal, bot, admin_chat_id, _stop_event, _runtime_generation
    cardinal = cardinal_obj
    tg = getattr(cardinal, 'telegram', None)
    bot = getattr(tg, 'bot', None) if tg is not None else None
    try:
        auth = getattr(tg, 'authorized_users', None)
        if isinstance(auth, dict) and auth:
            admin_chat_id = int(next(iter(auth.keys())))
    except Exception:
        pass

    with _runtime_lock:
        _stop_event.set()
        _runtime_generation += 1
        gen = _runtime_generation
        _stop_event = threading.Event()
        stop = _stop_event

    _load_all_state()
    _register_telegram_handlers()
    _start_event_workers(stop, gen)
    start_background_loops(stop, gen)
    threading.Thread(target=_recover_pending_orders_after_restart, daemon=True).start()
    logger.info(f'{LP} v{VERSION} инициализирован')


def on_delete(cardinal_obj) -> None:
    global _runtime_generation
    with _runtime_lock:
        _stop_event.set()
        _runtime_generation += 1
    _close_file_logging()
    logger.info(f'{LP} остановлен')


BIND_TO_PRE_INIT = [autolzt_pre_init]
BIND_TO_NEW_ORDER = [handle_new_order]
BIND_TO_NEW_MESSAGE = [handle_new_message]
BIND_TO_DELETE = [on_delete]
