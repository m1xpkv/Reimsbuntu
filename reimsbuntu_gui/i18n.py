import os

_CFG = os.path.expanduser("~/.config/reimsbuntu/lang")

def get_lang() -> str:
    try:
        v = open(_CFG, encoding="utf-8").read().strip().lower()
        if v in ("en", "ru"):
            return v
    except Exception:
        pass
    return "en"

def set_lang(lang: str) -> None:
    os.makedirs(os.path.dirname(_CFG), exist_ok=True)
    with open(_CFG, "w", encoding="utf-8") as f:
        f.write(lang if lang in ("en", "ru") else "en")

_TRANS = {
    "⟳ Перезапустить оболочку": "⟳ Restart Reimsbuntu Shell",
    "Перезапустить панель Reimsbuntu Shell и системный трей": "Restart Reimsbuntu Shell and system tray",

    "📡 Центр подключений": "📡 Connection Center",
    "Управление Wi-Fi и Bluetooth": "Manage Wi-Fi and Bluetooth",
    "Открыть или установить браузер Chromium": "Open or install Chromium browser",
    "Проверить обновления системы (OTA GitHub)": "Check for system updates (OTA GitHub)",

    "⏸ Пауза": "⏸ Pause",
    "▶ Старт": "▶ Resume",
    "Спящий режим (Гибернация)": "Hibernate",
    "Выключить ноутбук": "Shut Down",
    "Перезагрузить ноутбук": "Restart",
    "Новый профиль мощности": "New Power Profile",
    "Название (напр. Render)": "Name (e.g. Render)",
    "PL1 (длительный, Вт):": "PL1 (Sustained, W):",
    "PL2 (буст, Вт):": "PL2 (Boost, W):",
    "Создать и применить": "Create & Apply",
    "Сбросить стандартные": "Reset Defaults",
    "+ Пресет": "+ Preset",
    "Добавить свой лимит мощности PL1/PL2": "Add custom PL1/PL2 power limit",
    "Режим редактирования: удалить ненужные пресеты": "Edit mode: remove presets",
    "Full-screen (без рамок)": "Full-screen (borderless)",
    "Экран:": "Display:",
    "Вручную передать USB-ресивер G305 в macOS": "Pass G305 USB receiver to macOS",
    "Вручную вернуть USB-ресивер G305 в Linux и привязать usbhid": "Return G305 USB receiver to Linux (usbhid)",
    "G305 передана в macOS": "G305 passed to macOS",
    "G305 возвращена в Linux": "G305 returned to Linux",
    "Запуск рабочего стола LXQt...": "Launching LXQt Desktop...",
    "Вкл/Выкл звук": "Mute / Unmute Audio",
    "Нет устройств": "No output devices",
    "Вкл/Выкл микрофон": "Mute / Unmute Microphone",
    "Нет микрофонов": "No input devices",
    "Клиент Deskflow перезапущен в трей": "Deskflow restarted to tray",
    "Tahoe снята с паузы": "Tahoe resumed",
    "Tahoe на паузе (CPU/GPU = 0)": "Tahoe paused (CPU/GPU = 0)",
    "Tahoe остановлена, G305 возвращена в Linux": "Tahoe stopped, G305 returned to Linux",
    "macOS Tahoe активна": "macOS Tahoe running",
    "G305 в macOS (нажать для возврата в Linux)": "G305 in macOS (click to return to Linux)",
    "Deskflow активен (нажать чтобы показать окно)": "Deskflow running (click to show window)",
    "RTX 3050 зафиксирована на макс. частотах": "RTX 3050 locked at max clocks",
    "Угловой оверлей активен": "Corner HUD overlay active",
    "Chromium запущен (нажать чтобы открыть)": "Chromium running (click to open)",
    "PKG Power (Сейчас / Пик)": "PKG Power (Now / Peak)",
    "Энергопотребление пакета CPU (MSR 0x611)": "CPU Package Power Draw (MSR 0x611)",
    "Core Temp (Сейчас / Пик)": "Core Temp (Now / Peak)",
    "Температура кристалла x86_pkg_temp": "Package Die Temperature (x86_pkg_temp)",
    "Core Clock (Сейчас / Пик)": "Core Clock (Now / Peak)",
    "Максимальная активная частота ядер": "Max Active Core Frequency",
    "TPL / Лимиты мощности": "TPL / Power Limits",
    "Активные PL1 / PL2 из throttled.conf": "Active PL1 / PL2 from throttled.conf",
    "Порог троттлинга (PROCHOT)": "Thermal Throttle Limit (PROCHOT)",
    "Температура, при которой CPU начинает сбрасывать частоты (Trip_Temp_C)": "Temperature at which CPU throttles frequencies (Trip_Temp_C)",
    "Мониторинг CPU на паузе": "CPU telemetry paused",
    "Мониторинг CPU возобновлён": "CPU telemetry resumed",
    "Пиковые значения CPU сброшены": "CPU peak values reset",
    "Включить / выключить угловой оверлей": "Toggle corner HUD overlay",
    "Угловой оверлей включён": "Corner HUD overlay enabled",
    "Угловой оверлей выключен": "Corner HUD overlay disabled",
    "Включить / выключить Intel Turbo Boost": "Toggle Intel Turbo Boost",
    "Intel Turbo Boost включён": "Intel Turbo Boost enabled",
    "Intel Turbo Boost выключен (тихий режим)": "Intel Turbo Boost disabled (quiet mode)",
    "🧹 Очистить кэш": "🧹 Clean Cache",
    "Освободить кэш ОЗУ, apt, журналы и миниатюры": "Free RAM cache, apt, logs & thumbnails",
    "📁 Файлы": "📁 Files",
    "Открыть файловый менеджер (nautilus)": "Open File Manager (nautilus)",
    "📶 Wi-Fi / Сеть": "📶 Wi-Fi / Network",
    "Управление подключениями Wi-Fi и сетью": "Manage Wi-Fi and network connections",
    "↻ Deskflow": "↻ Deskflow",
    "Перезапустить клиент Deskflow в трей": "Restart Deskflow client to tray",
    "🖥 Рабочий стол": "🖥 Desktop (LXQt)",
    "Запустить оболочку рабочего стола LXQt": "Launch full LXQt desktop environment",
    "Яркость экрана": "Screen Brightness",
    "Цветовая температура: слева холодный (6500K), справа тёплый (2500K)": "Color temperature: left cool (6500K), right warm (2500K)",
    "Очистка кэшей и дефрагментация ОЗУ...": "Cleaning caches & compacting RAM...",
    "Кэш очищен, оперативная память освобождена": "Cache cleaned, RAM freed",
    "Открыть терминал": "Open Terminal",
    "Запустить консольную утилиту reims-ctl в терминале": "Open reims-ctl TUI in terminal",
    "Фиксировать высокие частоты RTX 3050 (P0 / Max Clock)": "Lock RTX 3050 at max clocks (P0)",
    "TGPU включён: частоты RTX 3050 зафиксированы": "TGPU enabled: RTX 3050 clocks locked",
    "TGPU выключен: авто-режим частот GPU": "TGPU disabled: GPU auto clocks",
        "Быстрые инструменты": "Quick Tools",
    "Профиль вентиляторов": "Fan profile",
    "Подсветка клавиатуры": "Keyboard light",
    "Яркость": "Brightness",
    "Лимиты мощности": "Power limits",
    "Телеметрия CPU": "CPU Telemetry",
    "Настройка углового HUD": "Corner HUD Overlay",
    "Выключить компьютер / ноутбук": "Shut Down",
    "Включить / выключить Turbo Boost / Core Performance Boost": "Toggle CPU Turbo Boost",
    "CPU Turbo Boost включён": "CPU Turbo Boost enabled",
    "CPU Turbo Boost выключен (тихий режим)": "CPU Turbo Boost disabled (quiet mode)",
    "TGPU включён: максимальная производительность GPU": "TGPU enabled: max GPU performance",
    "Тёмная тема": "Dark Theme",
    "Прозрачность текста HUD": "HUD Text Opacity",
    "Настройки внешнего вида": "Appearance & Settings",
    "Визуальный мониторинг CPU/GPU на паузе (кулеры работают штатно)": "CPU/GPU visual polling paused (fans still active)",
}

_REV_TRANS = {v: k for k, v in _TRANS.items()}

def tr(text: str) -> str:
    if get_lang() == "ru":
        return _REV_TRANS.get(text, text)
    return _TRANS.get(text, text)
