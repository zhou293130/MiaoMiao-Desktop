#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MeoMeo 真猫桌宠（极简纯享版：30帧全真生成动画 ＋ 35个原声WAV ＋ 全屏物理巡查 ＋ 键鼠急眼彩蛋）

设计原则：先做减法，再做加法。
- 零办公弹窗、零文字遮挡、零假静态图猫。
- 直接加载 MEO桌宠运行器\img\MiaoMiao 里的全部 30 帧真实生成动画 ＋ 同步原声 WAV（含用户在制作器新生成的动作和声音）。
- 完整物理桌面世界：任务栏漫步/小跑/潜行、爬屏幕左右侧边墙、趴在打开的软件窗口顶上散步、左键揪后脖颈拎起抛扔自由落体。
- 爆款级键鼠控制：实时同步敲键盘＋清脆机械键盘原声、打字太快急眼抗议喵叫、空格/回车意外翘后腿、轻抚猫头真实呼噜声、连戳生气背对。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import datetime
import hashlib
import io
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave
import winsound
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# 始终保持中文路径下 Qt5 稳定加载
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
REAL_PROJECT_DIR = os.environ.get("MEOMEO_PROJECT_DIR", "").strip() or PROJECT_DIR
if not os.path.isdir(REAL_PROJECT_DIR):
    REAL_PROJECT_DIR = PROJECT_DIR

try:
    os.chdir(PROJECT_DIR)
    import PyQt5

    _pyqt5_dir = os.path.dirname(PyQt5.__file__)
    _qt_root = os.path.join(_pyqt5_dir, "Qt5")
    _qt_bin = os.path.join(_qt_root, "bin")
    _qt_plugins = os.path.join(_qt_root, "plugins")
    _qt_platforms = os.path.join(_qt_plugins, "platforms")

    def _qt_rel(path: str) -> str:
        try:
            if os.path.commonpath([PROJECT_DIR, path]) == PROJECT_DIR:
                return os.path.relpath(path, PROJECT_DIR)
        except ValueError:
            pass
        return path

    os.environ["PATH"] = _pyqt5_dir + ";" + _qt_bin + ";" + os.environ.get("PATH", "")
    os.environ["QT_PLUGIN_PATH"] = _qt_rel(_qt_plugins)
    os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = _qt_rel(_qt_platforms)
    if hasattr(os, "add_dll_directory"):
        if os.path.exists(_pyqt5_dir):
            os.add_dll_directory(_pyqt5_dir)
        if os.path.exists(_qt_bin):
            os.add_dll_directory(_qt_bin)
except Exception:
    pass

import cv2
import numpy as np
from PyQt5.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PyQt5.QtGui import (
    QColor,
    QCursor,
    QFont,
    QIcon,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PyQt5.QtWidgets import (
    QAction,
    QApplication,
    QFileDialog,
    QGridLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)


# ============================================================
# 1. 苗苗 30 帧真实动作目录与原声映射表
# ============================================================

# (shime_id, 中文名, 默认帧间隔ms, 自动播音标志)
CORE_ACTIONS: tuple[tuple[str, str, int, bool], ...] = (
    ("01", "呼吸眨眼", 75, False),
    ("08_02", "揣手手", 80, False),
    ("15_03", "任务栏漫步", 52, False),
    ("17_04", "任务栏小跑", 38, True),
    ("16", "潜行摇摆", 56, False),
    ("28_03", "侧边爬墙", 55, True),
    ("14_03", "被拎后脖颈", 58, True),
    ("14", "钻塑料袋被拎起", 62, True),
    ("21", "快速敲键盘", 42, True),
    ("24", "抬头喵喵叫", 60, True),
    ("26_02", "赌气背对", 68, True),
    ("07_02", "舒适踩奶", 64, True),
    ("09", "贴脸蹭屏幕", 62, True),
    ("10_02", "翘后腿弹贝斯", 55, True),
    ("02", "舔爪洗脸", 65, True),
    ("03", "侧身舔毛", 68, False),
    ("04_02", "瞌睡打盹", 80, False),
    ("05", "左看右看", 66, False),
    ("06_02", "打哈欠伸懒腰", 66, True),
    ("11_02", "捂脸睡", 78, False),
    ("12", "埋粑粑", 58, True),
    ("13", "钻纸箱", 60, True),
    ("18", "暗中观察", 70, False),
    ("22", "歪头沉思", 68, False),
    ("23", "四脚朝上打滚", 58, True),
    ("25_03", "送羽毛弹力球", 58, True),
    ("27", "摆烂大睡", 82, False),
)

ACTION_INFO: dict[str, tuple[str, int, bool]] = {
    aid: (name, ms, play_sound) for aid, name, ms, play_sound in CORE_ACTIONS
}

# 双击/闲置随机展示的有趣动作池（洗牌袋不重样）
FUN_ACTION_POOL: tuple[str, ...] = (
    "13",     # 钻纸箱（带纸箱沙沙声+尾声喵）
    "14",     # 钻塑料袋被拎起（带塑料袋声）
    "10_02",  # 翘后腿弹贝斯
    "12",     # 埋粑粑
    "25_03",  # 送羽毛弹力球
    "07_02",  # 舒适踩奶（真实呼噜声）
    "09",     # 贴脸蹭屏幕
    "24",     # 抬头喵喵叫（真实连环喵）
    "06_02",  # 打哈欠伸懒腰
    "11_02",  # 捂脸睡
    "02",     # 舔爪洗脸
    "23",     # 四脚朝上打滚
    "18",     # 暗中观察
    "04_02",  # 瞌睡打盹
)

PASSIVE_IDLE_POOL: tuple[str, ...] = ("08_02", "01", "05", "22", "03", "04_02", "11_02", "02", "06_02")

VOLUME_PRESETS: dict[str, float] = {
    "quiet": 0.45,
    "medium": 0.80,
    "loud": 1.00,
}


# ============================================================
# 2. 极简配置持久化
# ============================================================

def default_config() -> dict[str, Any]:
    return {
        "scale_percent": 100,       # 75 / 100 / 125
        "sound_enabled": True,
        "volume_level": "medium",   # quiet | medium | loud
        "keyboard_sync": True,
        "mouse_sync": True,
        "roam_enabled": True,
        "active_pet": "MiaoMiao",
        "pos_x": None,
        "pos_y": None,
    }


class PetConfigStore:
    def __init__(self, project_dir: str):
        self.project_dir = Path(project_dir)
        self.path = self.project_dir / "meo_pet_config.json"
        self.data = self._load()

    def _load(self) -> dict[str, Any]:
        cfg = default_config()
        if self.path.is_file():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    cfg.update(raw)
            except Exception:
                pass
        if cfg.get("volume_level") not in VOLUME_PRESETS:
            cfg["volume_level"] = "medium"
        cfg["scale_percent"] = max(55, min(150, int(cfg.get("scale_percent", 100))))
        return cfg

    def save(self) -> None:
        try:
            tmp = self.path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.path)
        except Exception:
            pass


# ============================================================
# 3. 30 帧真动作加载器（直接对接 MEO桌宠运行器\img\<PetName>\）
# ============================================================

def _imread_unicode(path: Path) -> np.ndarray | None:
    try:
        buf = np.fromfile(str(path), dtype=np.uint8)
        if buf.size == 0:
            return None
        return cv2.imdecode(buf, cv2.IMREAD_UNCHANGED)
    except Exception:
        return None


def _bgra_to_pixmap(bgra: np.ndarray) -> QPixmap:
    rgba = cv2.cvtColor(bgra, cv2.COLOR_BGRA2RGBA)
    h, w, _ = rgba.shape
    qimg = QImage(rgba.data, w, h, w * 4, QImage.Format_RGBA8888).copy()
    return QPixmap.fromImage(qimg)


class RealPetAssetLoader:
    """
    直接读取 MEO桌宠运行器\img\<pet_name>\ 中的全部 30 帧真实 PNG 与匹配原声 WAV：
    - 零冗余复制，自动发现用户在 MeoMeo桌宠.exe 里新生成的任何自定义动作和声音！
    - 支持多只真动作宠物目录（例如 MEO桌宠运行器\img\MiaoMiao + 用户导入的第 2 只真猫目录）。
    """

    def __init__(self, project_dir: str):
        self.project_dir = Path(project_dir)
        self.img_root = self._locate_img_root()
        self._frame_cache: dict[tuple[str, str, bool], list[QPixmap]] = {}
        self._action_index: dict[str, dict[str, list[Path]]] = {}
        self._sound_index: dict[str, dict[str, Path]] = {}
        self._custom_names: dict[str, str] = {}
        self.reload()

    def _locate_img_root(self) -> Path:
        for base in (self.project_dir, Path(PROJECT_DIR)):
            for folder in ("MEO桌宠运行器", "苗苗桌宠Shimeji"):
                cand = base / folder / "img"
                if cand.is_dir():
                    return cand
        return self.project_dir / "MEO桌宠运行器" / "img"

    def reload(self) -> None:
        self._frame_cache.clear()
        self._action_index.clear()
        self._sound_index.clear()
        self._custom_names = self._load_behavior_names()

        if not self.img_root.is_dir():
            return

        for pet_dir in sorted(self.img_root.iterdir()):
            if not pet_dir.is_dir():
                continue
            pet_name = pet_dir.name
            groups: dict[str, list[tuple[int, Path]]] = {}
            for png in pet_dir.glob("shime_*.png"):
                m = re.match(r"^shime_(.+)_(\d+)\.png$", png.name)
                if m:
                    groups.setdefault(m.group(1), []).append((int(m.group(2)), png))
            if not groups:
                continue
            self._action_index[pet_name] = {
                aid: [p for _, p in sorted(items, key=lambda x: x[0])]
                for aid, items in groups.items()
            }
            sounds: dict[str, Path] = {}
            for sdir_name in ("sound", "sounds"):
                sdir = pet_dir / sdir_name
                if not sdir.is_dir():
                    continue
                for wav in sdir.glob("sound_*.wav"):
                    aid = wav.stem[len("sound_") :]
                    sounds.setdefault(aid, wav)
            self._sound_index[pet_name] = sounds

    def _load_behavior_names(self) -> dict[str, str]:
        names: dict[str, str] = {}
        conf_dir = self.img_root.parent / "conf"
        for fname in ("behaviornames_zh_CN.properties", "user-behaviornames.properties"):
            fp = conf_dir / fname
            if not fp.is_file():
                continue
            try:
                for line in fp.read_text(encoding="utf-8", errors="ignore").splitlines():
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k = k.strip()
                    if k.startswith("MiaoMiao_Behavior_"):
                        aid = k[len("MiaoMiao_Behavior_") :]
                        names[aid] = v.strip()
            except Exception:
                continue
        return names

    def list_pets(self) -> list[str]:
        pets = sorted(self._action_index.keys())
        if "MiaoMiao" in pets:
            pets.remove("MiaoMiao")
            pets.insert(0, "MiaoMiao")
        return pets or ["MiaoMiao"]

    def list_actions(self, pet_name: str) -> list[str]:
        return sorted(self._action_index.get(pet_name, {}).keys())

    def list_custom_actions(self, pet_name: str) -> list[tuple[str, str]]:
        """返回用户在制作器中新生成/导入的自定义动作（不在默认 27 个数字编号内）。"""
        core_ids = {aid for aid, _, _, _ in CORE_ACTIONS}
        result: list[tuple[str, str]] = []
        for aid in self.list_actions(pet_name):
            if aid in core_ids or re.fullmatch(r"\d+(?:_\d+)?", aid):
                continue
            label = self._custom_names.get(aid, aid)
            result.append((aid, label))
        return result

    def get_action_label(self, action_id: str) -> str:
        if action_id in ACTION_INFO:
            return ACTION_INFO[action_id][0]
        return self._custom_names.get(action_id, action_id)

    def get_sound_path(self, pet_name: str, action_id: str) -> Path | None:
        pet_sounds = self._sound_index.get(pet_name, {})
        if action_id in pet_sounds:
            return pet_sounds[action_id]
        # 尝试去掉后缀变体（如 02_02 -> 02）
        base = action_id.split("_")[0]
        if base in pet_sounds:
            return pet_sounds[base]
        return None

    def has_action(self, pet_name: str, action_id: str) -> bool:
        return action_id in self._action_index.get(pet_name, {})

    def resolve_action_id(self, pet_name: str, preferred_id: str) -> str:
        pet_acts = self._action_index.get(pet_name, {})
        if preferred_id in pet_acts:
            return preferred_id
        for fallback in ("08_02", "01"):
            if fallback in pet_acts:
                return fallback
        return next(iter(pet_acts.keys()), preferred_id)

    def get_frames(self, pet_name: str, action_id: str, flip_x: bool = False) -> list[QPixmap]:
        resolved = self.resolve_action_id(pet_name, action_id)
        key = (pet_name, resolved, flip_x)
        if key in self._frame_cache:
            return self._frame_cache[key]

        paths = self._action_index.get(pet_name, {}).get(resolved, [])
        pixmaps: list[QPixmap] = []
        for p in paths:
            img = _imread_unicode(p)
            if img is None or img.ndim != 3 or img.shape[2] != 4:
                continue
            if flip_x:
                img = cv2.flip(img, 1)
            pixmaps.append(_bgra_to_pixmap(img))

        if not pixmaps:
            blank = np.zeros((256, 256, 4), dtype=np.uint8)
            cv2.circle(blank, (128, 148), 64, (130, 180, 240, 255), -1)
            pixmaps = [_bgra_to_pixmap(blank)]

        self._frame_cache[key] = pixmaps
        return pixmaps

    def get_portrait(self, pet_name: str) -> QPixmap:
        return self.get_frames(pet_name, "01", False)[0]

    def dir_signature(self) -> tuple[int, int]:
        """快速扫描素材目录动作帧与声音总数，用于自动感知制作器刚新增的动作。"""
        if not self.img_root.is_dir():
            return (0, 0)
        png_count = 0
        wav_count = 0
        try:
            for pet_dir in self.img_root.iterdir():
                if not pet_dir.is_dir():
                    continue
                png_count += sum(1 for _ in pet_dir.glob("shime_*_0.png"))
                for sdir_name in ("sound", "sounds"):
                    sdir = pet_dir / sdir_name
                    if sdir.is_dir():
                        wav_count += sum(1 for _ in sdir.glob("sound_*.wav"))
        except OSError:
            pass
        return (png_count, wav_count)


# ============================================================
# 4. 原声 WAV 均衡播放引擎（自动去开头静音 ＋ 智能响度均衡 ＋ 零延迟停播）
# ============================================================

class RealSoundEngine:
    """
    直接读取每个动作生成的真实 WAV，自动：
    1. 裁掉开头静音段（让喵叫/敲键盘/呼噜一触发就立刻出声，零拖沓）；
    2. 响度均衡到清晰舒适的 -3 dB 峰值（修复部分原视频声音过小听不清的问题）；
    3. 按用户音量档位写出到纯 ASCII 缓存目录，通过 winsound.SND_FILENAME | SND_ASYNC 稳定异步秒播、瞬间切停！
       （彻底绕开 Windows Python 禁止 SND_MEMORY | SND_ASYNC 组合的底层限制）
    """

    def __init__(self, assets: RealPetAssetLoader, store: PetConfigStore):
        self.assets = assets
        self.store = store
        self._base_pcm_cache: dict[str, tuple[int, int, np.ndarray]] = {}
        self._wav_bytes_cache: dict[tuple[str, float, float | None], bytes] = {}
        self._wav_file_cache: dict[tuple[str, float, float | None], Path] = {}
        self._click_file_cache: dict[tuple[str, float], Path] = {}
        self._groove_file_cache: dict[float, Path] = {}
        self._cache_dir = self._init_ascii_cache_dir()
        self._current_key: str = ""
        self._last_play_at: float = 0.0
        self._muted_for_test: bool = False

    def set_muted_for_test(self, muted: bool) -> None:
        self._muted_for_test = muted
        if muted:
            self.stop()

    @staticmethod
    def _init_ascii_cache_dir() -> Path:
        candidates = []
        pub = os.environ.get("PUBLIC", "").strip()
        if pub:
            candidates.append(Path(pub) / "MEOMEO_AudioCache")
        candidates.append(Path(tempfile.gettempdir()) / "meomeo_audio_cache")
        for cand in candidates:
            try:
                cand.mkdir(parents=True, exist_ok=True)
                return cand
            except OSError:
                continue
        return Path(tempfile.gettempdir())

    def _get_cached_wav_file(self, wav_path: Path, volume: float, max_seconds: float | None = None) -> Path | None:
        key = (str(wav_path), round(volume, 2), max_seconds)
        cached = self._wav_file_cache.get(key)
        if cached is not None and cached.is_file():
            return cached
        data = self._build_wav_bytes(wav_path, volume, max_seconds=max_seconds)
        if not data:
            return None
        # 增加版本号后缀避免复用旧版偏轻缓存
        digest = hashlib.md5(f"v2|{wav_path}|{volume:.2f}|{max_seconds}".encode("utf-8")).hexdigest()[:14]
        out_path = self._cache_dir / f"sfx_{digest}.wav"
        try:
            out_path.write_bytes(data)
            self._wav_file_cache[key] = out_path
            return out_path
        except OSError:
            return None

    def _get_mouse_click_file(self, button: str, volume: float) -> Path | None:
        """合成清脆真实的微动鼠标咔嗒声 WAV（左键偏清脆，右键略沉）。"""
        key = (button, round(volume, 2))
        cached = self._click_file_cache.get(key)
        if cached is not None and cached.is_file():
            return cached
        rate = 22050
        dur = 0.055
        n = int(rate * dur)
        t = np.arange(n, dtype=np.float32) / rate
        rng = np.random.default_rng(101 if button == "left" else 202)
        noise = rng.standard_normal(n).astype(np.float32)
        f1 = 2450.0 if button == "left" else 1850.0
        f2 = 4100.0 if button == "left" else 3100.0
        # 微动按下瞬态 + 14ms 后回弹轻咔
        env1 = np.exp(-t * 210.0)
        t2 = np.maximum(0.0, t - 0.015)
        env2 = np.where(t >= 0.015, np.exp(-t2 * 260.0) * 0.45, 0.0)
        wave_sig = (
            (np.sin(2.0 * np.pi * f1 * t) * 0.55 + np.sin(2.0 * np.pi * f2 * t) * 0.25 + noise * 0.35) * env1
            + (np.sin(2.0 * np.pi * (f1 * 1.15) * t2) * 0.5 + noise * 0.3) * env2
        )
        peak = float(np.max(np.abs(wave_sig))) or 1.0
        pcm = np.clip((wave_sig / peak) * 19500.0 * volume, -32767.0, 32767.0).astype(np.int16)
        out_path = self._cache_dir / f"mouse_click_{button}_{int(round(volume * 100))}.wav"
        try:
            with wave.open(str(out_path), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(rate)
                wf.writeframes(pcm.tobytes())
            self._click_file_cache[key] = out_path
            return out_path
        except OSError:
            return None

    def play_mouse_click(self, button: str = "left") -> bool:
        if self._muted_for_test or not self.store.data.get("sound_enabled", True) or sys.platform != "win32":
            return False
        vol = VOLUME_PRESETS.get(str(self.store.data.get("volume_level", "medium")), 0.80)
        wav_file = self._get_mouse_click_file(button, vol)
        if wav_file is None:
            return False
        try:
            winsound.PlaySound(str(wav_file), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            self._current_key = f"mouse:{button}"
            self._last_play_at = time.monotonic()
            return True
        except Exception:
            return False

    def _get_music_groove_file(self, volume: float) -> Path | None:
        """合成 120 BPM 轻快治愈猫猫小电音/马林巴节拍循环 WAV（零外部版权风险，配合戴耳机摇头蹦迪）。"""
        key = round(volume, 2)
        cached = self._groove_file_cache.get(key)
        if cached is not None and cached.is_file():
            return cached
        rate = 22050
        bpm = 120.0
        beat = 60.0 / bpm  # 0.5s per beat
        bars = 8           # 4.0s seamless loop
        dur = beat * bars
        n = int(rate * dur)
        t = np.arange(n, dtype=np.float32) / rate
        sig = np.zeros(n, dtype=np.float32)

        # 轻快可爱五声音阶马林巴旋律 (C5-E5-G5-A5-G5-E5-D5-E5)
        melody = [
            (0.0, 523.25), (0.5, 659.25), (1.0, 783.99), (1.5, 880.00),
            (2.0, 783.99), (2.5, 659.25), (3.0, 587.33), (3.5, 659.25),
            (4.0, 523.25), (4.5, 659.25), (5.0, 783.99), (5.5, 1046.50),
            (6.0, 880.00), (6.5, 783.99), (7.0, 659.25), (7.5, 587.33),
        ]
        for b_pos, freq in melody:
            t0 = b_pos * beat
            i0 = int(t0 * rate)
            ln = min(n - i0, int(rate * 0.34))
            if ln <= 0:
                continue
            lt = np.arange(ln, dtype=np.float32) / rate
            env = np.exp(-lt * 10.5) * np.minimum(1.0, lt / 0.008)
            tone = np.sin(2.0 * np.pi * freq * lt) * 0.65 + np.sin(2.0 * np.pi * freq * 2.0 * lt) * 0.18
            sig[i0 : i0 + ln] += tone * env * 0.42

        # 温暖 Q 弹低音鼓 + 弹跳贝斯（每拍 0.5s 踩在猫猫点头瞬间！）
        bass_notes = [130.81, 130.81, 164.81, 164.81, 174.61, 174.61, 146.83, 196.00]
        for bi in range(bars):
            i0 = int(bi * beat * rate)
            ln = min(n - i0, int(rate * 0.28))
            if ln > 0:
                lt = np.arange(ln, dtype=np.float32) / rate
                # 软弹底鼓
                f_kick = 120.0 * np.exp(-lt * 22.0) + 48.0
                phase = 2.0 * np.pi * np.cumsum(f_kick) / rate
                kick = np.sin(phase) * np.exp(-lt * 16.0) * 0.45
                # 弹跳贝斯
                bf = bass_notes[bi % len(bass_notes)]
                bass = np.sin(2.0 * np.pi * bf * lt) * np.exp(-lt * 7.0) * 0.30
                sig[i0 : i0 + ln] += kick + bass
            # 反拍轻沙锤
            i_hat = int((bi + 0.5) * beat * rate)
            hl = min(n - i_hat, int(rate * 0.06))
            if hl > 0:
                rng = np.random.default_rng(300 + bi)
                ht = np.arange(hl, dtype=np.float32) / rate
                sig[i_hat : i_hat + hl] += rng.standard_normal(hl).astype(np.float32) * np.exp(-ht * 55.0) * 0.14

        peak = float(np.max(np.abs(sig))) or 1.0
        pcm = np.clip((sig / peak) * 20500.0 * volume, -32767.0, 32767.0).astype(np.int16)
        out_path = self._cache_dir / f"kitty_groove_v1_{int(round(volume * 100))}.wav"
        try:
            with wave.open(str(out_path), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(rate)
                wf.writeframes(pcm.tobytes())
            self._groove_file_cache[key] = out_path
            return out_path
        except OSError:
            return None

    def play_music_groove(self) -> bool:
        if self._muted_for_test or not self.store.data.get("sound_enabled", True) or sys.platform != "win32":
            return False
        vol = VOLUME_PRESETS.get(str(self.store.data.get("volume_level", "medium")), 0.80)
        wav_file = self._get_music_groove_file(vol)
        if wav_file is None:
            return False
        try:
            winsound.PlaySound(
                str(wav_file),
                winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP | winsound.SND_NODEFAULT,
            )
            self._current_key = "music_groove:L"
            self._last_play_at = time.monotonic()
            return True
        except Exception:
            return False

    def _load_normalized_pcm(self, wav_path: Path) -> tuple[int, int, np.ndarray] | None:
        cache_key = str(wav_path)
        if cache_key in self._base_pcm_cache:
            return self._base_pcm_cache[cache_key]
        try:
            with wave.open(str(wav_path), "rb") as wf:
                channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                rate = wf.getframerate()
                raw = wf.readframes(wf.getnframes())
            if sampwidth != 2 or not raw:
                return None

            pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
            if channels > 1:
                pcm = pcm.reshape(-1, channels)
                mono = np.mean(pcm, axis=1)
            else:
                pcm = pcm.reshape(-1, 1)
                mono = pcm[:, 0]

            peak = float(np.max(np.abs(mono))) if mono.size else 0.0
            if peak < 15.0:
                return None

            # 1. 用 60ms 能量窗跳过开头底噪静音，直接定位到真正有喵叫/哒哒/呼噜/纸箱声的起声点！
            win = max(64, int(rate * 0.06))
            n_wins = max(1, mono.size // win)
            trimmed = mono[: n_wins * win].reshape(n_wins, win)
            win_rms = np.sqrt(np.mean(trimmed * trimmed, axis=1))
            max_rms = float(np.max(win_rms)) if win_rms.size else 0.0
            if max_rms > 10.0:
                active_wins = np.where(win_rms >= max(30.0, max_rms * 0.24))[0]
                if active_wins.size > 0:
                    start_idx = max(0, int(active_wins[0]) * win - int(rate * 0.04))
                    end_idx = min(pcm.shape[0], (int(active_wins[-1]) + 1) * win + int(rate * 0.25))
                    if end_idx - start_idx > int(rate * 0.20):
                        pcm = pcm[start_idx:end_idx]

            # 2. 基于 RMS 响度均衡 + 柔和限幅（防止单点微爆音把整段喵叫/呼噜声压得太小！）
            cur_rms = float(np.sqrt(np.mean(pcm * pcm))) if pcm.size else 0.0
            cur_peak = float(np.max(np.abs(pcm))) if pcm.size else 1.0
            if cur_rms > 8.0:
                # 目标清晰响度约 -14 dBFS (RMS ~6200)，上限增益 24x 防抬起底噪
                gain = min(24.0, 6200.0 / cur_rms)
            else:
                gain = min(18.0, 24000.0 / max(1.0, cur_peak))
            boosted = pcm * gain
            # 软限幅防削波失真：超过 25000 平滑压向 30500
            limit = 25000.0
            over = np.abs(boosted) > limit
            if np.any(over):
                sign = np.sign(boosted[over])
                excess = (np.abs(boosted[over]) - limit) / 6000.0
                boosted[over] = sign * (limit + 5500.0 * np.tanh(excess))
            pcm = np.clip(boosted, -31500.0, 31500.0)

            entry = (rate, channels, pcm)
            self._base_pcm_cache[cache_key] = entry
            return entry
        except Exception:
            return None

    def _build_wav_bytes(self, wav_path: Path, volume: float, max_seconds: float | None = None) -> bytes | None:
        key = (str(wav_path), round(volume, 2), max_seconds)
        if key in self._wav_bytes_cache:
            return self._wav_bytes_cache[key]

        loaded = self._load_normalized_pcm(wav_path)
        if loaded is None:
            return None
        rate, channels, pcm = loaded
        if max_seconds is not None and max_seconds > 0:
            limit = int(rate * max_seconds)
            if pcm.shape[0] > limit:
                pcm = pcm[:limit].copy()
                # 尾部 40ms 淡出防咔嗒声
                fade = min(int(rate * 0.04), pcm.shape[0])
                if fade > 1:
                    ramp = np.linspace(1.0, 0.0, fade, dtype=np.float32).reshape(-1, 1)
                    pcm[-fade:] *= ramp

        scaled = np.clip(pcm * volume, -32767.0, 32767.0).astype(np.int16)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(channels)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            wf.writeframes(scaled.tobytes())
        data = buf.getvalue()
        self._wav_bytes_cache[key] = data
        return data

    def play_action(
        self,
        pet_name: str,
        action_id: str,
        *,
        loop: bool = False,
        max_seconds: float | None = None,
        force: bool = False,
    ) -> bool:
        if self._muted_for_test or not self.store.data.get("sound_enabled", True):
            return False
        if sys.platform != "win32":
            return False

        wav_path = self.assets.get_sound_path(pet_name, action_id)
        if wav_path is None:
            return False

        now = time.monotonic()
        play_key = f"{pet_name}:{action_id}:{'L' if loop else 'O'}"
        if not force and play_key == self._current_key and (now - self._last_play_at) < 1.2:
            return True

        vol = VOLUME_PRESETS.get(str(self.store.data.get("volume_level", "medium")), 0.80)
        wav_file = self._get_cached_wav_file(wav_path, vol, max_seconds=max_seconds)
        if wav_file is None:
            return False

        flags = winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT
        if loop:
            flags |= winsound.SND_LOOP
        try:
            winsound.PlaySound(str(wav_file), flags)
            self._current_key = play_key
            self._last_play_at = now
            return True
        except Exception:
            return False

    def stop(self) -> None:
        self._current_key = ""
        if sys.platform == "win32":
            try:
                winsound.PlaySound(None, winsound.SND_ASYNC)
            except Exception:
                pass


# ============================================================
# 5. 零钩子安全全局键盘轮询 + Win32 真实打开窗口顶边探测
# ============================================================

TRACKED_VKS: tuple[int, ...] = (
    0x08, 0x09, 0x0D, 0x20,  # Backspace, Tab, Enter, Space
    0xBA, 0xBB, 0xBC, 0xBD, 0xBE, 0xBF,
    *range(0x30, 0x3A),  # 0-9
    *range(0x41, 0x5B),  # A-Z
)

VK_TO_LABEL: dict[int, str] = {
    0x08: "←",
    0x09: "⇥",
    0x0D: "↵",
    0x20: "♪",
    0xBA: ";",
    0xBB: "+",
    0xBC: ",",
    0xBD: "~",
    0xBE: ".",
    0xBF: "?",
    **{vk: chr(vk) for vk in range(0x30, 0x3A)},
    **{vk: chr(vk) for vk in range(0x41, 0x5B)},
}


@dataclass
class TypingParticle:
    kind: str  # "note1" | "note2" | "sparkle" | "heart" | "char"
    text: str
    x: float   # 相对 256×256 动作画布的逻辑坐标（允许超出 [0, 256] 进入透明气口！）
    y: float
    vx: float
    vy: float
    color: QColor
    size: float
    age: float
    life: float
    phase: float
    rot: float
    rot_vel: float


class TypingParticleSystem:
    """
    敲键盘时从键盘左右两侧缤纷飘起的音符、字母与可爱符号粒子系统：
    - 音符（单八分 ♪ / 双连八分 ♫）、四角星 ✦、小爱心 ♥ 全部纯矢量绘制（高 DPI 锐利不乱码）；
    - 字母与可爱符号带白色贴纸描边 + 糖果色填充，无论深色代码框还是浅色桌面都超清晰！
    """

    PALETTE: tuple[str, ...] = (
        "#FF5C93",  # 樱花粉
        "#38A3FF",  # 晴空蓝
        "#FFA928",  # 奶杏橙
        "#22C997",  # 薄荷绿
        "#9B6BFF",  # 香芋紫
        "#FF6F61",  # 珊瑚红
    )
    DECO_SYMBOLS: tuple[str, ...] = ("!", "?", "#", "@", "~", "+", "★", "&")
    DEMO_LETTERS: tuple[str, ...] = ("M", "E", "O", "A", "S", "D", "K", "W", "Q", "Z")

    def __init__(self):
        self.particles: list[TypingParticle] = []
        self._side_toggle: int = 0

    def clear(self) -> None:
        self.particles.clear()

    def spawn_for_vks(self, vks: list[int], burst_intensity: int = 1) -> None:
        if not vks:
            return
        # 每次敲键生成 1–2 个粒子，键盘左右两边交替齐飞；快打时两边同时冒出！
        spawn_count = 2 if (len(vks) >= 2 or burst_intensity >= 6) else 1
        for i in range(spawn_count):
            vk = vks[i % len(vks)]
            side = -1 if (self._side_toggle % 2 == 0) else 1
            self._side_toggle += 1
            self._spawn_one(side=side, vk=vk)
        if len(self.particles) > 30:
            self.particles = self.particles[-30:]

    def spawn_demo_pulse(self) -> None:
        """右键试看「快速敲键盘」时，同步从键盘左右两边轻快飘出音符与字母。"""
        side = -1 if (self._side_toggle % 2 == 0) else 1
        self._side_toggle += 1
        self._spawn_one(side=side, vk=None)
        if len(self.particles) > 24:
            self.particles = self.particles[-24:]

    def spawn_music_notes(self) -> None:
        """听歌摇头蹦迪时，从左右耳机两侧持续飘起缤纷音符与星光。"""
        for side in (-1, 1):
            sx = random.uniform(42.0, 74.0) if side < 0 else random.uniform(180.0, 212.0)
            vx = random.uniform(-34.0, -10.0) if side < 0 else random.uniform(10.0, 34.0)
            kind = random.choice(("note1", "note2", "note2", "sparkle"))
            self.particles.append(
                TypingParticle(
                    kind=kind,
                    text="",
                    x=sx,
                    y=random.uniform(70.0, 108.0),
                    vx=vx,
                    vy=random.uniform(-98.0, -64.0),
                    color=QColor(random.choice(self.PALETTE)),
                    size=random.uniform(13.5, 18.5),
                    age=0.0,
                    life=random.uniform(0.95, 1.38),
                    phase=random.uniform(0.0, math.tau),
                    rot=random.uniform(-16.0, 16.0),
                    rot_vel=random.uniform(-22.0, 22.0),
                )
            )
        if len(self.particles) > 28:
            self.particles = self.particles[-28:]

    def spawn_celebration_burst(self) -> None:
        """潜行抓鼠标成功时，爆出几颗粉金小爱心与星光庆祝！"""
        for i in range(6):
            side = -1 if i % 2 == 0 else 1
            self.particles.append(
                TypingParticle(
                    kind="heart" if i % 2 == 0 else "sparkle",
                    text="",
                    x=128.0 + side * random.uniform(24.0, 62.0),
                    y=random.uniform(76.0, 128.0),
                    vx=side * random.uniform(18.0, 48.0),
                    vy=random.uniform(-118.0, -74.0),
                    color=QColor(random.choice(self.PALETTE)),
                    size=random.uniform(12.5, 17.0),
                    age=0.0,
                    life=random.uniform(0.90, 1.35),
                    phase=random.uniform(0.0, math.tau),
                    rot=random.uniform(-20.0, 20.0),
                    rot_vel=random.uniform(-28.0, 28.0),
                )
            )
        if len(self.particles) > 28:
            self.particles = self.particles[-28:]

    def _spawn_one(self, side: int, vk: int | None) -> None:
        # 基于 shime_21 像素坐标实测：键盘左沿 x≈40..62, 右沿 x≈158..184, 高度 y≈186..204
        if side < 0:
            sx = random.uniform(22.0, 56.0)
            vx = random.uniform(-40.0, -14.0)
        else:
            sx = random.uniform(168.0, 206.0)
            vx = random.uniform(14.0, 42.0)
        sy = random.uniform(172.0, 196.0)
        vy = random.uniform(-128.0, -84.0)

        color = QColor(random.choice(self.PALETTE))
        roll = random.random()
        label = VK_TO_LABEL.get(vk, "") if vk is not None else ""

        if roll < 0.24:
            kind, text = "note1", ""
            size = random.uniform(13.5, 18.0)
        elif roll < 0.44:
            kind, text = "note2", ""
            size = random.uniform(14.5, 19.0)
        elif roll < 0.78:
            kind = "char"
            if label and label not in ("♪", "←", "⇥") and random.random() < 0.72:
                text = label
            else:
                text = random.choice(self.DEMO_LETTERS if random.random() < 0.62 else self.DECO_SYMBOLS)
            size = random.uniform(13.0, 17.5)
        elif roll < 0.90:
            kind, text = "sparkle", ""
            size = random.uniform(11.5, 15.5)
        else:
            kind, text = "heart", ""
            size = random.uniform(11.5, 15.0)

        self.particles.append(
            TypingParticle(
                kind=kind,
                text=text,
                x=sx,
                y=sy,
                vx=vx,
                vy=vy,
                color=color,
                size=size,
                age=0.0,
                life=random.uniform(1.05, 1.52),
                phase=random.uniform(0.0, math.tau),
                rot=random.uniform(-18.0, 18.0),
                rot_vel=random.uniform(-24.0, 24.0),
            )
        )

    def step(self, dt: float) -> bool:
        if not self.particles:
            return False
        alive: list[TypingParticle] = []
        for p in self.particles:
            p.age += dt
            if p.age >= p.life:
                continue
            # 轻盈上升 + 空气阻力减速 + 温柔左右摆动
            p.vx *= 0.965
            p.vy *= 0.985
            p.x += (p.vx + math.sin(p.age * 5.2 + p.phase) * 16.0) * dt
            p.y += p.vy * dt
            p.rot += p.rot_vel * dt
            alive.append(p)
        self.particles = alive
        return True

    def draw(self, painter: QPainter, sprite_origin_x: float, sprite_origin_y: float, sprite_size: float) -> None:
        if not self.particles:
            return
        sc = sprite_size / 256.0
        painter.save()
        painter.translate(sprite_origin_x, sprite_origin_y)
        painter.scale(sc, sc)

        for p in self.particles:
            t = p.age / max(0.01, p.life)
            # 弹性弹出 + 后半段丝滑淡出
            if t < 0.16:
                u = t / 0.16
                pop = 0.35 + 0.85 * math.sin(u * math.pi * 0.65)
            else:
                pop = 1.0 + 0.08 * math.sin((t - 0.16) * math.pi)
            alpha = 1.0 if t < 0.62 else max(0.0, 1.0 - (t - 0.62) / 0.38)
            if alpha <= 0.02:
                continue

            painter.save()
            painter.setOpacity(alpha)
            painter.translate(p.x, p.y)
            painter.rotate(p.rot)
            painter.scale(pop, pop)

            if p.kind == "note1":
                self._draw_note_single(painter, p.size, p.color)
            elif p.kind == "note2":
                self._draw_note_double(painter, p.size, p.color)
            elif p.kind == "sparkle":
                self._draw_sparkle(painter, p.size, p.color)
            elif p.kind == "heart":
                self._draw_heart(painter, p.size, p.color)
            else:
                self._draw_sticker_char(painter, p.text, p.size, p.color)

            painter.restore()

        painter.restore()

    @staticmethod
    def _draw_note_single(painter: QPainter, s: float, color: QColor) -> None:
        # 白色贴纸描边底层 + 糖果色八分音符 ♪
        path = QPainterPath()
        path.addEllipse(QRectF(-s * 0.42, s * 0.05, s * 0.48, s * 0.36))
        stem = QPainterPath()
        stem.moveTo(s * 0.02, s * 0.22)
        stem.lineTo(s * 0.02, -s * 0.56)
        stem.cubicTo(s * 0.32, -s * 0.44, s * 0.46, -s * 0.16, s * 0.24, s * 0.02)

        for width, pen_col in ((5.2, QColor(255, 255, 255, 240)), (2.4, color)):
            pen = QPen(pen_col, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(stem)
        painter.setPen(QPen(QColor(255, 255, 255, 245), 2.6))
        painter.setBrush(color)
        painter.drawPath(path)

    @staticmethod
    def _draw_note_double(painter: QPainter, s: float, color: QColor) -> None:
        # 双连八分音符 ♫
        h1 = QPainterPath()
        h1.addEllipse(QRectF(-s * 0.58, s * 0.12, s * 0.40, s * 0.30))
        h2 = QPainterPath()
        h2.addEllipse(QRectF(s * 0.06, s * 0.02, s * 0.40, s * 0.30))
        frame = QPainterPath()
        frame.moveTo(-s * 0.21, s * 0.24)
        frame.lineTo(-s * 0.21, -s * 0.46)
        frame.lineTo(s * 0.43, -s * 0.56)
        frame.lineTo(s * 0.43, s * 0.14)
        beam = QPainterPath()
        beam.moveTo(-s * 0.21, -s * 0.36)
        beam.lineTo(s * 0.43, -s * 0.46)

        for width, pen_col in ((5.0, QColor(255, 255, 255, 240)), (2.2, color)):
            painter.setPen(QPen(pen_col, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(frame)
            painter.drawPath(beam)
        painter.setPen(QPen(QColor(255, 255, 255, 245), 2.4))
        painter.setBrush(color)
        painter.drawPath(h1)
        painter.drawPath(h2)

    @staticmethod
    def _draw_sparkle(painter: QPainter, s: float, color: QColor) -> None:
        r = s * 0.58
        ir = r * 0.28
        path = QPainterPath()
        path.moveTo(0, -r)
        path.quadTo(ir * 0.4, -ir * 0.4, r, 0)
        path.quadTo(ir * 0.4, ir * 0.4, 0, r)
        path.quadTo(-ir * 0.4, ir * 0.4, -r, 0)
        path.quadTo(-ir * 0.4, -ir * 0.4, 0, -r)
        path.closeSubpath()
        painter.setPen(QPen(QColor(255, 255, 255, 245), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.setBrush(color)
        painter.drawPath(path)

    @staticmethod
    def _draw_heart(painter: QPainter, s: float, color: QColor) -> None:
        r = s * 0.50
        path = QPainterPath()
        path.moveTo(0, r * 0.85)
        path.cubicTo(-r * 1.15, r * 0.10, -r * 1.05, -r * 0.92, 0, -r * 0.30)
        path.cubicTo(r * 1.05, -r * 0.92, r * 1.15, r * 0.10, 0, r * 0.85)
        path.closeSubpath()
        painter.setPen(QPen(QColor(255, 255, 255, 245), 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.setBrush(color)
        painter.drawPath(path)

    @staticmethod
    def _draw_sticker_char(painter: QPainter, text: str, s: float, color: QColor) -> None:
        font = QFont("Microsoft YaHei UI")
        font.setPixelSize(max(11, int(round(s * 1.08))))
        font.setBold(True)
        path = QPainterPath()
        path.addText(0, 0, font, text)
        br = path.boundingRect()
        path.translate(-br.center().x(), -br.center().y())
        # 白色粗贴纸描边 + 彩色糖果字，深浅桌面全都跳脱可爱
        painter.setPen(QPen(QColor(255, 255, 255, 245), 4.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(path)
        painter.setPen(Qt.NoPen)
        painter.setBrush(color)
        painter.drawPath(path)


class GlobalKeyPoller:
    """纯轮询无钩子键盘检测（安全无杀软误报）。"""

    def __init__(self):
        self._user32 = ctypes.windll.user32 if sys.platform == "win32" else None
        self._prev_down: set[int] = set()

    def poll_pressed_vks(self) -> list[int]:
        if self._user32 is None:
            return []
        pressed: list[int] = []
        down: set[int] = set()
        for vk in TRACKED_VKS:
            if self._user32.GetAsyncKeyState(vk) & 0x8000:
                down.add(vk)
                if vk not in self._prev_down:
                    pressed.append(vk)
        self._prev_down = down
        return pressed


class GlobalMousePoller:
    """零钩子安全全局鼠标轮询（追踪屏幕光标位置与左/右键实时按下事件）。"""

    def __init__(self):
        self._user32 = ctypes.windll.user32 if sys.platform == "win32" else None
        self._prev_x: int | None = None
        self._prev_y: int | None = None
        self._prev_l: bool = False
        self._prev_r: bool = False

    def poll(self, screen_rect: QRect) -> tuple[float, float, float, bool, bool, bool, bool]:
        """返回 (norm_x, norm_y, moved_px, l_down, r_down, l_just_clicked, r_just_clicked)。"""
        if self._user32 is None:
            return 0.5, 0.5, 0.0, False, False, False, False
        pt = wintypes.POINT()
        if not self._user32.GetCursorPos(ctypes.byref(pt)):
            return 0.5, 0.5, 0.0, False, False, False, False
        x, y = int(pt.x), int(pt.y)
        moved = 0.0 if self._prev_x is None else math.hypot(x - self._prev_x, y - self._prev_y)
        self._prev_x, self._prev_y = x, y

        l_down = bool(self._user32.GetAsyncKeyState(0x01) & 0x8000)
        r_down = bool(self._user32.GetAsyncKeyState(0x02) & 0x8000)
        l_click = l_down and not self._prev_l
        r_click = r_down and not self._prev_r
        self._prev_l, self._prev_r = l_down, r_down

        w = max(1, screen_rect.width())
        h = max(1, screen_rect.height())
        nx = max(0.0, min(1.0, (x - screen_rect.left()) / w))
        ny = max(0.0, min(1.0, (y - screen_rect.top()) / h))
        return nx, ny, moved, l_down, r_down, l_click, r_click


class MouseDeskRenderer:
    """
    渲染「坐那同步用鼠标」实时动作（高萌大眼视线跟随升级版）：
    - 优先采用苗苗超萌圆眼近景真帧 18_暗中观察（14~29 帧无杂点），随鼠标所在区域实时切真实视线：
      鼠标在左 → 真帧歪眼看左；鼠标在右 → 对称看右；鼠标偏上 → 好奇仰看；居中 → 灵动大眼直视！
    - 真实虎斑左前爪自然搭在复古迷你小键盘上，右前爪从右肩平滑伸出 1:1 实时滑动无线鼠标；
    - 同步响应左右键按下：鼠标按压回弹 + 猫猫可爱微点小头 + 粉/蓝柔和点击微光圈。
    """

    def __init__(self, assets: RealPetAssetLoader):
        self.assets = assets
        # pet_name -> dict(center, left, right, up, left_paw, right_paw, is_closeup)
        self._parts_cache: dict[str, dict[str, Any]] = {}

    @staticmethod
    def _extract_tabby_paw(im: np.ndarray, mirror: bool = False) -> QPixmap:
        crop = im[154:232, 125:155].copy()
        if mirror:
            crop = cv2.flip(crop, 1)
        ph, pw = crop.shape[:2]
        yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
        nx = (xx - pw * 0.50) / (pw * 0.48)
        ny_top = np.clip((yy - 1.0) / 14.0, 0.0, 1.0)
        side_fade = np.clip(1.0 - np.maximum(0.0, np.abs(nx) - 0.58) / 0.42, 0.0, 1.0)
        bot_round = np.where(yy > ph - 12, np.clip(1.0 - (nx**2) * 0.55, 0.0, 1.0), 1.0)
        crop[:, :, 3] = np.clip(crop[:, :, 3].astype(np.float32) * ny_top * side_fade * bot_round, 0, 255).astype(np.uint8)
        return _bgra_to_pixmap(crop)

    @staticmethod
    def _prep_closeup_bust(im: np.ndarray, flip_x: bool = False) -> QPixmap:
        bust = cv2.flip(im, 1) if flip_x else im.copy()
        # 底部边缘柔和羽化进桌面后方，衔接自然无硬切
        bust[212:, :, 3] = 0
        for row in range(196, 212):
            fade = max(0.0, (212 - row) / 16.0)
            bust[row, :, 3] = np.clip(bust[row, :, 3].astype(np.float32) * fade, 0, 255).astype(np.uint8)
        return _bgra_to_pixmap(bust)

    def _get_parts(self, pet_name: str) -> dict[str, Any]:
        if pet_name in self._parts_cache:
            return self._parts_cache[pet_name]

        # 1. 从 01 提取真实毛色左右前爪（自定义猫如无 01 则自动回退安全色）
        right_paw: QPixmap | None = None
        left_paw: QPixmap | None = None
        p01_id = self.assets.resolve_action_id(pet_name, "01")
        p01_paths = self.assets._action_index.get(pet_name, {}).get(p01_id, [])
        if p01_paths:
            im0 = _imread_unicode(p01_paths[0])
            if im0 is not None and im0.ndim == 3 and im0.shape[2] == 4:
                right_paw = self._extract_tabby_paw(im0, mirror=False)
                left_paw = self._extract_tabby_paw(im0, mirror=True)

        if right_paw is None:
            blank = np.zeros((78, 30, 4), dtype=np.uint8)
            cv2.ellipse(blank, (15, 40), (11, 34), 0, 0, 360, (83, 126, 168, 255), -1)
            right_paw = _bgra_to_pixmap(blank)
            left_paw = right_paw

        # 2. 优先使用超萌大眼近景 18_暗中观察（clean frames: 14..29）
        center_frames: list[QPixmap] = []
        left_frames: list[QPixmap] = []
        right_frames: list[QPixmap] = []
        up_frames: list[QPixmap] = []
        is_closeup = False

        p18_paths = self.assets._action_index.get(pet_name, {}).get("18", [])
        if len(p18_paths) >= 29:
            def _load18(indices: tuple[int, ...], flip_x: bool = False) -> list[QPixmap]:
                out: list[QPixmap] = []
                for idx in indices:
                    if 0 <= idx < len(p18_paths):
                        im = _imread_unicode(p18_paths[idx])
                        if im is not None and im.ndim == 3 and im.shape[2] == 4:
                            out.append(self._prep_closeup_bust(im, flip_x=flip_x))
                return out

            # 14~19 & 24~26: 干净超萌大圆眼正看；20~23: 灵动看左；镜像 20~23: 灵动看右；27/26: 好奇仰看且耳尖完整
            center_frames = _load18((14, 15, 16, 17, 18, 19, 18, 17, 24, 25, 26, 25))
            left_frames = _load18((20, 21, 22, 23, 22, 21))
            right_frames = _load18((20, 21, 22, 23, 22, 21), flip_x=True)
            up_frames = _load18((27, 27, 26, 27))
            is_closeup = bool(center_frames)

        # 回退方案（当自定义第 2 只猫没有 18 动作时，优先用 22 歪头或 01 坐姿）
        if not center_frames:
            fallback_id = "22" if self.assets.has_action(pet_name, "22") else p01_id
            for p in self.assets._action_index.get(pet_name, {}).get(fallback_id, []):
                im = _imread_unicode(p)
                if im is None or im.ndim != 3 or im.shape[2] != 4:
                    continue
                torso = im.copy()
                torso[196:, :, 3] = 0
                for row in range(186, 196):
                    fade = max(0.0, (196 - row) / 10.0)
                    torso[row, :, 3] = np.clip(torso[row, :, 3].astype(np.float32) * fade, 0, 255).astype(np.uint8)
                center_frames.append(_bgra_to_pixmap(torso))
            if not center_frames:
                center_frames = [self.assets.get_portrait(pet_name)]
            left_frames = center_frames
            right_frames = center_frames
            up_frames = center_frames

        bundle = {
            "center": center_frames,
            "left": left_frames or center_frames,
            "right": right_frames or center_frames,
            "up": up_frames or center_frames,
            "left_paw": left_paw,
            "right_paw": right_paw,
            "is_closeup": is_closeup,
        }
        self._parts_cache[pet_name] = bundle
        return bundle

    def draw(
        self,
        painter: QPainter,
        pet_name: str,
        frame_idx: int,
        sprite_origin_x: float,
        sprite_origin_y: float,
        sprite_size: float,
        norm_x: float,
        norm_y: float,
        l_down: bool,
        r_down: bool,
    ) -> None:
        parts = self._get_parts(pet_name)
        is_closeup = bool(parts["is_closeup"])

        # 根据鼠标位置自动挑选超萌大眼视线方向！
        if is_closeup:
            if norm_x < 0.35:
                seq = parts["left"]
            elif norm_x > 0.65:
                seq = parts["right"]
            elif norm_y < 0.28:
                seq = parts["up"]
            else:
                seq = parts["center"]
        else:
            seq = parts["center"]

        torso_pm: QPixmap = seq[(frame_idx // 2) % len(seq)]
        left_paw_pm: QPixmap = parts["left_paw"]
        right_paw_pm: QPixmap = parts["right_paw"]

        painter.save()
        sc = sprite_size / 256.0
        painter.translate(sprite_origin_x, sprite_origin_y)
        painter.scale(sc, sc)

        # 1. 超萌大眼上半身（随鼠标轻倾 ＋ 点击时可爱微点小头）
        click_nod = 2.6 if (l_down or r_down) else 0.0
        lean_deg = (norm_x - 0.5) * 5.2
        painter.save()
        if is_closeup:
            # 18_暗中观察近景胸像：大圆眼清晰饱满，0.78 比例完美贴在桌面后
            painter.translate(122.0, 188.0 + click_nod)
            painter.rotate(lean_deg)
            painter.scale(0.79, 0.79)
            painter.translate(-128.0, -206.0)
            painter.drawPixmap(0, 0, torso_pm)
        else:
            painter.translate(116.0, 188.0 + click_nod)
            painter.rotate(lean_deg)
            painter.translate(-128.0, -188.0)
            painter.drawPixmap(0, 10, torso_pm)
        painter.restore()

        # 2. 迷你桌面垫（贴合底部任务栏）
        desk = QPainterPath()
        desk.moveTo(38, 188)
        desk.lineTo(216, 188)
        desk.quadTo(228, 188, 230, 198)
        desk.lineTo(234, 230)
        desk.quadTo(234, 240, 222, 240)
        desk.lineTo(32, 240)
        desk.quadTo(20, 240, 20, 230)
        desk.lineTo(26, 198)
        desk.quadTo(28, 188, 38, 188)
        desk.closeSubpath()

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(20, 24, 34, 48))
        painter.drawPath(desk.translated(0, 4))

        d_grad = QLinearGradient(32, 188, 226, 240)
        d_grad.setColorAt(0.0, QColor("#3E4350"))
        d_grad.setColorAt(1.0, QColor("#292D36"))
        painter.setPen(QPen(QColor("#5C6273"), 1.5))
        painter.setBrush(d_grad)
        painter.drawPath(desk)

        # 右侧深色鼠标垫区
        painter.setPen(QPen(QColor("#4F5565"), 1.1))
        painter.setBrush(QColor("#22262F"))
        painter.drawRoundedRect(QRectF(128, 194, 92, 40), 7, 7)

        # 左侧复古迷你小键盘（和 21_快速敲键盘 同色系呼应）
        painter.setPen(QPen(QColor("#D0C9C2"), 1.2))
        painter.setBrush(QColor("#F4F1EC"))
        painter.drawRoundedRect(QRectF(36, 198, 76, 30), 5, 5)
        for kr in range(3):
            for kc in range(6):
                color = "#4B505C"
                if kr == 2 and kc == 0:
                    color = "#4299E1"
                elif kr == 2 and kc == 5:
                    color = "#E55353"
                elif kr == 2 and kc in (2, 3):
                    color = "#ECC94B"
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(color))
                painter.drawRoundedRect(QRectF(40 + kc * 11.2, 202 + kr * 8.0, 9.0, 5.8), 1.5, 1.5)

        # 2.5 真实虎斑左前爪自然搭在左侧小键盘上（补全双手桌面感）
        if is_closeup:
            lsh_x, lsh_y = 92.0 + (norm_x - 0.5) * 3.0, 162.0 + click_nod * 0.5
            lpaw_tx, lpaw_ty = 78.0, 206.0 + (1.4 if (l_down or r_down) else 0.0)
            ldx, ldy = lpaw_tx - lsh_x, lpaw_ty - lsh_y
            ldist = max(32.0, math.hypot(ldx, ldy))
            langle = math.degrees(math.atan2(ldy, ldx)) - 90.0
            painter.save()
            painter.translate(lsh_x, lsh_y)
            painter.rotate(langle)
            painter.scale(0.96, (ldist + 10.0) / max(1, left_paw_pm.height()))
            painter.drawPixmap(int(-left_paw_pm.width() * 0.50), -4, left_paw_pm)
            painter.restore()

        # 3. 随屏幕鼠标 1:1 滑动的 3D 无线鼠标
        mx = 150.0 + norm_x * 46.0
        my = 206.0 + norm_y * 16.0
        click_dip = 2.8 if (l_down or r_down) else 0.0
        my_draw = my + click_dip

        # 点击时的柔和糖果色点击微光圈
        if l_down or r_down:
            glow_col = QColor(255, 110, 158, 120) if l_down else QColor(86, 178, 255, 120)
            painter.setPen(QPen(glow_col, 2.2))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QPointF(mx, my_draw), 23, 14)

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(5, 7, 12, 125))
        painter.drawEllipse(QPointF(mx + 2, my + 12), 18, 8)

        mouse_rect = QRectF(mx - 17, my_draw - 9, 34, 21)
        m_grad = QLinearGradient(mouse_rect.topLeft(), mouse_rect.bottomRight())
        m_grad.setColorAt(0.0, QColor("#FFFFFF"))
        m_grad.setColorAt(0.55, QColor("#EAE6E0"))
        m_grad.setColorAt(1.0, QColor("#CCC6BE"))
        painter.setPen(QPen(QColor("#9A938B"), 1.3))
        painter.setBrush(m_grad)
        painter.drawRoundedRect(mouse_rect, 10, 9)

        if l_down:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255, 110, 148, 205))
            painter.drawRoundedRect(QRectF(mx - 15.5, my_draw - 8, 14.5, 10), 5, 4)
        if r_down:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(92, 174, 255, 205))
            painter.drawRoundedRect(QRectF(mx + 1, my_draw - 8, 14.5, 10), 5, 4)

        painter.setPen(QPen(QColor("#B5AEA7"), 1.0))
        painter.drawLine(QPointF(mx, my_draw - 8), QPointF(mx, my_draw + 2))
        painter.drawLine(QPointF(mx - 15, my_draw + 2), QPointF(mx + 15, my_draw + 2))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#5C5753"))
        painter.drawRoundedRect(QRectF(mx - 2.0, my_draw - 6.5, 4.0, 7.0), 1.8, 1.8)

        # 4. 苗苗真实虎斑毛色右前爪从右肩平滑伸出搭在鼠标上（1:1 实时跟随！）
        sh_x = (149.0 if is_closeup else 136.0) + (norm_x - 0.5) * 3.5
        sh_y = (162.0 if is_closeup else 152.0) + click_nod * 0.5
        paw_tx, paw_ty = mx - 1.0, my_draw - 1.0
        dx, dy = paw_tx - sh_x, paw_ty - sh_y
        dist = max(32.0, math.hypot(dx, dy))
        angle_deg = math.degrees(math.atan2(dy, dx)) - 90.0

        painter.save()
        painter.translate(sh_x, sh_y)
        painter.rotate(angle_deg)
        scale_y = (dist + 12.0) / max(1, right_paw_pm.height())
        painter.scale(1.00, scale_y)
        painter.drawPixmap(int(-right_paw_pm.width() * 0.50), -4, right_paw_pm)
        painter.restore()

        painter.restore()


class MusicDanceRenderer:
    """
    渲染「🎧 听歌摇头蹦迪」零成本实时节拍动画（120 BPM 萌猫 DJ 打碟摇摆版）：
    - 复用苗苗超萌大眼真帧 18_暗中观察，随 120 BPM 踩点左右摇摆 + 弹跳点头；
    - 立体珊瑚粉无线耳机头梁从耳后自然绕过（绝不遮脸不压耳），左右耳罩带节拍脉动光环；
    - 身前配一台迷你炫酷双碟 DJ 打碟台（双黑胶旋转 + 糖果色动态 EQ 频谱柱 + 双真爪打碟拍节拍），
      自然承接上半身且视觉拉满！
    """

    def __init__(self, mouse_desk: MouseDeskRenderer):
        self.mouse_desk = mouse_desk

    def draw(
        self,
        painter: QPainter,
        pet_name: str,
        elapsed: float,
        sprite_origin_x: float,
        sprite_origin_y: float,
        sprite_size: float,
    ) -> None:
        parts = self.mouse_desk._get_parts(pet_name)
        is_closeup = bool(parts["is_closeup"])
        left_paw: QPixmap = parts["left_paw"]
        right_paw: QPixmap = parts["right_paw"]

        # 120 BPM: 每拍 0.5 秒
        beat_phase = elapsed * math.tau * 1.0
        sway = math.sin(beat_phase)
        bounce = abs(math.sin(beat_phase))
        bob_y = -bounce * 7.5
        tilt_deg = sway * 8.5

        if is_closeup:
            if sway < -0.45:
                seq = parts["left"]
            elif sway > 0.45:
                seq = parts["right"]
            else:
                seq = parts["center"]
        else:
            seq = parts["center"]
        bust_pm: QPixmap = seq[int(elapsed * 6) % len(seq)]

        painter.save()
        sc = sprite_size / 256.0
        painter.translate(sprite_origin_x, sprite_origin_y)
        painter.scale(sc, sc)

        # 1. 苗苗上半身 + 粉色包耳无线耳机（头梁绕在耳后，耳罩贴在头侧绝不挡眼！）
        painter.save()
        painter.translate(128.0, 194.0 + bob_y)
        painter.rotate(tilt_deg)

        if is_closeup:
            # 先画头梁（在猫头后方，立体自然不压耳朵）
            self._draw_headband_back(painter)
            painter.save()
            painter.scale(0.80, 0.80)
            painter.translate(-128.0, -206.0)
            painter.drawPixmap(0, 0, bust_pm)
            painter.restore()
            # 再画两侧粉嫩耳罩与节拍音浪光圈（紧贴头廓两侧，不遮挡大眼睛）
            self._draw_earcups_front(painter, bounce)
        else:
            self._draw_headband_back(painter, y_shift=14.0, scale=0.82)
            painter.save()
            painter.translate(-128.0, -188.0)
            painter.drawPixmap(0, 0, bust_pm)
            painter.restore()
            self._draw_earcups_front(painter, bounce, y_shift=14.0, scale=0.82)

        painter.restore()

        # 2. 迷你潮流 DJ 打碟台（紧贴桌面底沿，完美衔接猫猫胸口）
        deck = QPainterPath()
        deck.moveTo(38, 188)
        deck.lineTo(218, 188)
        deck.quadTo(230, 188, 232, 198)
        deck.lineTo(236, 230)
        deck.quadTo(236, 240, 224, 240)
        deck.lineTo(32, 240)
        deck.quadTo(20, 240, 20, 230)
        deck.lineTo(26, 198)
        deck.quadTo(28, 188, 38, 188)
        deck.closeSubpath()

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 92, 147, int(36 + bounce * 38)))
        painter.drawPath(deck.translated(0, 4))

        d_grad = QLinearGradient(30, 188, 226, 240)
        d_grad.setColorAt(0.0, QColor("#35394A"))
        d_grad.setColorAt(1.0, QColor("#212430"))
        painter.setPen(QPen(QColor("#6E7491"), 1.5))
        painter.setBrush(d_grad)
        painter.drawPath(deck)

        # 左右双旋转迷你黑胶转盘
        spin_deg = (elapsed * 220.0) % 360.0
        for cx, accent in ((74.0, "#FF6B9D"), (182.0, "#38B6FF")):
            cy = 213.0
            painter.setPen(QPen(QColor("#525870"), 1.3))
            painter.setBrush(QColor("#171922"))
            painter.drawEllipse(QPointF(cx, cy), 25.0, 16.0)
            painter.setPen(QPen(QColor("#33384B"), 1.0))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), 18.0, 11.2)
            # 旋转光点指示转速
            rad = math.radians(spin_deg if cx < 128 else -spin_deg)
            gx = cx + math.cos(rad) * 15.0
            gy = cy + math.sin(rad) * 9.5
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(accent))
            painter.drawEllipse(QPointF(gx, gy), 3.0, 2.2)
            painter.drawEllipse(QPointF(cx, cy), 6.2, 4.0)

        # 中间糖果色动态 EQ 频谱条（随节拍跳动！）
        eq_colors = ("#FF5C93", "#FFA928", "#22C997", "#38A3FF", "#9B6BFF")
        for idx, col in enumerate(eq_colors):
            h_bar = 6.0 + 18.0 * abs(math.sin(beat_phase * 2.0 + idx * 0.85))
            bx = 109.0 + idx * 8.0
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(col))
            painter.drawRoundedRect(QRectF(bx, 229.0 - h_bar, 5.4, h_bar), 2.2, 2.2)

        # 3. 苗苗真实虎斑双前爪踩点打碟！
        l_tap = math.sin(beat_phase * 2.0) * 5.0
        r_tap = math.sin(beat_phase * 2.0 + math.pi) * 5.0
        for sh_x, tx, ty, pm in (
            (92.0 + sway * 3.0, 76.0, 208.0 + l_tap, left_paw),
            (164.0 + sway * 3.0, 180.0, 208.0 + r_tap, right_paw),
        ):
            sh_y = 160.0 + bob_y * 0.4
            dx, dy = tx - sh_x, ty - sh_y
            dist = max(32.0, math.hypot(dx, dy))
            ang = math.degrees(math.atan2(dy, dx)) - 90.0
            painter.save()
            painter.translate(sh_x, sh_y)
            painter.rotate(ang)
            painter.scale(0.95, (dist + 10.0) / max(1, pm.height()))
            painter.drawPixmap(int(-pm.width() * 0.5), -4, pm)
            painter.restore()

        painter.restore()

    @staticmethod
    def _draw_headband_back(painter: QPainter, y_shift: float = 0.0, scale: float = 1.0) -> None:
        painter.save()
        painter.translate(0.0, y_shift)
        painter.scale(scale, scale)
        band = QPainterPath()
        band.moveTo(-56.0, -104.0)
        band.cubicTo(-66.0, -172.0, 66.0, -172.0, 56.0, -104.0)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor("#D94A7B"), 9.5, Qt.SolidLine, Qt.RoundCap))
        painter.drawPath(band)
        painter.setPen(QPen(QColor("#FF79A8"), 5.8, Qt.SolidLine, Qt.RoundCap))
        painter.drawPath(band)
        painter.setPen(QPen(QColor(255, 255, 255, 155), 1.8, Qt.SolidLine, Qt.RoundCap))
        painter.drawPath(band.translated(0.0, -1.5))
        painter.restore()

    @staticmethod
    def _draw_earcups_front(painter: QPainter, bounce: float, y_shift: float = 0.0, scale: float = 1.0) -> None:
        painter.save()
        painter.translate(0.0, y_shift)
        painter.scale(scale, scale)
        pulse_alpha = int(115 + bounce * 130)
        for sign in (-1, 1):
            cx, cy = sign * 56.0, -102.0
            painter.setPen(QPen(QColor(84, 212, 255, pulse_alpha), 2.2))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QPointF(cx + sign * 4.5, cy), 12.0 + bounce * 4.5, 19.0 + bounce * 4.5)
            painter.setPen(QPen(QColor("#D8CFD4"), 1.2))
            painter.setBrush(QColor("#FFF8FA"))
            painter.drawRoundedRect(QRectF(cx - 7.5, cy - 17.0, 15.0, 34.0), 7.5, 7.5)
            ox = cx + sign * 4.5
            g = QLinearGradient(ox - 7, cy - 16, ox + 7, cy + 16)
            g.setColorAt(0.0, QColor("#FF8BB6"))
            g.setColorAt(1.0, QColor("#E24478"))
            painter.setPen(QPen(QColor("#B82B59"), 1.3))
            painter.setBrush(g)
            painter.drawRoundedRect(QRectF(ox - 6.8, cy - 15.0, 13.6, 30.0), 6.8, 6.8)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255, 240, 160, int(185 + bounce * 70)))
            painter.drawEllipse(QPointF(ox + sign * 1.0, cy), 3.0, 4.8)
        painter.restore()


def enumerate_visible_window_ledges(ignore_hwnds: set[int], screen_rect: QRect) -> list[QRect]:
    """探测当前桌面上可见的普通应用窗口，供苗苗趴在浏览器/软件窗口顶部散步和落脚。"""
    if sys.platform != "win32":
        return []
    user32 = ctypes.windll.user32
    ledges: list[QRect] = []
    EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def _callback(hwnd: int, _lparam: int) -> bool:
        if hwnd in ignore_hwnds:
            return True
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        ex_style = user32.GetWindowLongW(hwnd, -20)  # GWL_EXSTYLE
        if ex_style & 0x00000080:  # WS_EX_TOOLWINDOW
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return True
        w = rect.right - rect.left
        h = rect.bottom - rect.top
        # 过滤过小窗口和几乎全屏占满顶部的最大化窗口（否则顶边在屏幕外没法站）
        if w < 220 or h < 140:
            return True
        if rect.top < screen_rect.top() + 80 or rect.top > screen_rect.bottom() - 80:
            return True
        ledges.append(QRect(rect.left, rect.top, w, h))
        return True

    try:
        user32.EnumWindows(EnumWindowsProc(_callback), 0)
    except Exception:
        pass
    return ledges


# ============================================================
# 6. 导入第 2 只真动作宠物工具（支持目录 / ZIP，绝不塞假静图）
# ============================================================

def import_second_real_pet(source: Path, img_root: Path, pet_name: str) -> tuple[bool, str]:
    """导入用户用 MeoMeo桌宠.exe 生成的第 2 只真猫动作包（PNG 帧 + WAV 声音）。"""
    safe_name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", pet_name).strip()[:24]
    if not safe_name:
        return False, "宠物名称不能为空。"
    target_dir = img_root / safe_name
    sound_dir = target_dir / "sound"
    target_dir.mkdir(parents=True, exist_ok=True)
    sound_dir.mkdir(parents=True, exist_ok=True)

    copied_png = 0
    copied_wav = 0

    if source.is_file() and source.suffix.lower() == ".zip":
        with zipfile.ZipFile(source, "r") as zf:
            members = [m for m in zf.namelist() if not m.startswith("__MACOSX")]
            # 防止路径穿越
            for m in members:
                if ".." in Path(m).parts or m.startswith("/"):
                    return False, f"压缩包包含非法路径：{m}"
            action_id = "01"
            if "config.json" in members:
                try:
                    info = json.loads(zf.read("config.json").decode("utf-8"))
                    if info.get("action_id"):
                        action_id = str(info["action_id"])
                except Exception:
                    pass
            for m in members:
                base = Path(m).name
                low = base.lower()
                if low.endswith(".png"):
                    if base.startswith("frame_"):
                        idx = base[len("frame_") : -4]
                        out_name = f"shime_{action_id}_{idx}.png"
                    elif base.startswith("shime_"):
                        out_name = base
                    else:
                        continue
                    (target_dir / out_name).write_bytes(zf.read(m))
                    copied_png += 1
                elif low.endswith(".wav"):
                    out_wav = base if base.startswith("sound_") else f"sound_{action_id}.wav"
                    (sound_dir / out_wav).write_bytes(zf.read(m))
                    copied_wav += 1
    elif source.is_dir():
        for png in source.glob("shime_*.png"):
            shutil.copy2(png, target_dir / png.name)
            copied_png += 1
        for ssub in (source / "sound", source / "sounds", source):
            if ssub.is_dir():
                for wav in ssub.glob("sound_*.wav"):
                    shutil.copy2(wav, sound_dir / wav.name)
                    copied_wav += 1

    if copied_png == 0:
        shutil.rmtree(target_dir, ignore_errors=True)
        return False, "所选目录或 ZIP 中没有找到有效的 30 帧桌宠动画图片（shime_*.png / frame_*.png）。"
    return True, f"已成功导入「{safe_name}」：{copied_png} 张动画帧、{copied_wav} 个原声音效！"


# ============================================================
# 7. 双猫同屏交接临时真动画窗（仅当存在第 2 只真动画猫时触发）
# ============================================================

def _ensure_win32_topmost(widget: QWidget | None) -> None:
    """用 Win32 原生 SetWindowPos 轻量化保活置顶（绝不抢焦点，防止被 Windows 11 任务栏压到后面）。"""
    if sys.platform != "win32" or widget is None:
        return
    try:
        if not widget.isVisible():
            return
        hwnd = int(widget.winId())
        if hwnd <= 0:
            return
        # HWND_TOPMOST = -1; SWP_NOSIZE(0x1) | SWP_NOMOVE(0x2) | SWP_NOACTIVATE(0x10) | SWP_NOOWNERZORDER(0x200)
        ctypes.windll.user32.SetWindowPos(
            wintypes.HWND(hwnd),
            wintypes.HWND(-1),
            0,
            0,
            0,
            0,
            0x0001 | 0x0002 | 0x0010 | 0x0200,
        )
    except Exception:
        pass


class PartnerRealCatWindow(QWidget):
    def __init__(self, assets: RealPetAssetLoader, pet_name: str, sprite_size: int):
        super().__init__(None)
        self.assets = assets
        self.pet_name = pet_name
        self.sprite_size = sprite_size
        self.action_id = "17_04"
        self.flip_x = True
        self.frame_idx = 0

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.resize(sprite_size, sprite_size)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(45)

    def set_pose(self, action_id: str, flip_x: bool) -> None:
        self.action_id = action_id
        self.flip_x = flip_x
        self.frame_idx = 0
        self.update()

    def _tick(self) -> None:
        frames = self.assets.get_frames(self.pet_name, self.action_id, self.flip_x)
        if frames:
            self.frame_idx = (self.frame_idx + 1) % len(frames)
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        frames = self.assets.get_frames(self.pet_name, self.action_id, self.flip_x)
        if frames:
            pm = frames[self.frame_idx % len(frames)].scaled(
                self.width(), self.height(), Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            p.drawPixmap((self.width() - pm.width()) // 2, self.height() - pm.height(), pm)
        p.end()


# ============================================================
# 8. 极简真猫主桌宠窗口（全屏物理 ＋ 30帧真动作 ＋ 真原声 ＋ 键鼠急眼）
# ============================================================

class MeoMinimalPetWindow(QWidget):
    def __init__(self, project_dir: str, *, persist_config: bool = True, muted_for_test: bool = False):
        super().__init__(None)
        self.project_dir = project_dir
        self.store = PetConfigStore(project_dir)
        self.assets = RealPetAssetLoader(project_dir)
        self.sound = RealSoundEngine(self.assets, self.store)
        if muted_for_test:
            self.sound.set_muted_for_test(True)
        self.key_poller = GlobalKeyPoller()
        self.mouse_poller = GlobalMousePoller()
        self.mouse_desk = MouseDeskRenderer(self.assets)
        self.music_dance = MusicDanceRenderer(self.mouse_desk)
        self.typing_fx = TypingParticleSystem()
        self._persist_config: bool = persist_config
        self._last_assets_sig: tuple[int, int] = self.assets.dir_signature()
        self._last_demo_fx_at: float = 0.0
        self._sprite_size_px: int = 208
        self._pad_x_px: int = 44
        self._pad_top_px: int = 20
        self._win_w_px: int = 296
        self._win_h_px: int = 228

        # 3 个爆款零成本动作状态：听歌摇头蹦迪 / 潜行飞扑抓鼠标 / 防偷窥捂脸不看(Ctrl+Shift+H)
        self._music_started_at: float = 0.0
        self._music_last_note_at: float = 0.0
        self._music_uses_real_clip: bool = False
        self._stalk_stage: str = ""
        self._stalk_stage_until: float = 0.0
        self._cover_stage: str = ""
        self._cover_stage_until: float = 0.0
        self._prev_boss_hotkey_down: bool = False

        pets = self.assets.list_pets()
        active = str(self.store.data.get("active_pet", "MiaoMiao"))
        self.pet_name: str = active if active in pets else pets[0]

        # 动画与物理状态
        self.action_id: str = "08_02"
        self.flip_x: bool = False  # False=朝左(素材原朝向), True=朝右
        self.frame_idx: int = 0
        self.state: str = "idle"  # idle | walk | run | stalk | climb_left | climb_right | drag | fall | typing | rage | kick | fun | sulk | pet | handover
        self.state_until: float = 0.0

        self.vx: float = 0.0
        self.vy: float = 0.0
        self._surface_top_y: int | None = None
        self._surface_left_x: int | None = None
        self._surface_right_x: int | None = None

        # 鼠标拖拽 / 抛扔 / 摸头 / 连戳检测
        self._dragging = False
        self._drag_offset = QPoint()
        self._drag_start_pos = QPoint()
        self._drag_history: list[tuple[float, int, int]] = []
        self._click_times: list[float] = []
        self._pet_last_x: float | None = None
        self._pet_last_dir: int = 0
        self._pet_reversals: list[float] = []
        self._pet_toggle: int = 0

        # 键鼠同步 ＋ 打快急眼 ＋ 空格翘后腿 ＋ 坐那同步用鼠标
        self._recent_key_times: list[float] = []
        self._last_typing_at: float = 0.0
        self._space_enter_count: int = 0
        self._rage_cooldown_until: float = 0.0
        self._typing_sound_playing: bool = False
        self._mouse_nx: float = 0.5
        self._mouse_ny: float = 0.5
        self._mouse_smooth_nx: float = 0.5
        self._mouse_smooth_ny: float = 0.5
        self._mouse_l_down: bool = False
        self._mouse_r_down: bool = False
        self._last_mouse_active_at: float = 0.0
        self._mouse_demo_until: float = 0.0
        self._manual_action_until: float = 0.0

        # 洗牌袋防重复动作
        self._fun_bag: list[str] = []

        # 双猫真动画交接状态
        self._partner_win: PartnerRealCatWindow | None = None
        self._handover_stage: str = ""
        self._handover_tick: int = 0
        self._handover_next_pet: str = ""
        self._handover_home = QPoint(0, 0)

        self.setWindowTitle("MeoMeo 真猫桌宠")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMouseTracking(True)

        self._apply_size(initial=True)
        self._setup_tray()

        # 定时器：物理循环(33fps) / 动画帧循环 / 键盘轮询 / 自主巡查决策
        self._phys_timer = QTimer(self)
        self._phys_timer.timeout.connect(self._on_physics_tick)
        self._phys_timer.start(30)

        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._on_anim_tick)
        self._anim_timer.start(65)

        self._key_timer = QTimer(self)
        self._key_timer.timeout.connect(self._on_key_poll)
        self._key_timer.start(30)

        self._ai_timer = QTimer(self)
        self._ai_timer.timeout.connect(self._on_ai_tick)
        self._ai_timer.start(900)

        # Win11 任务栏置顶保活（不抢焦点；弹出菜单或弹窗时自动避让）
        self._topmost_timer = QTimer(self)
        self._topmost_timer.timeout.connect(self._on_topmost_tick)
        self._topmost_timer.start(1200)

        # 启动时轻轻喵一声打招呼（有画面有真声，无文字弹窗）
        self.play_action("24", state="fun", duration=2.4, play_sound=True, max_sound_sec=2.3)

    # ---------- 尺寸与屏幕坐标 ----------

    def _screen_rect(self) -> QRect:
        return QApplication.primaryScreen().availableGeometry()

    def _sprite_origin(self) -> tuple[int, int]:
        return self._pad_x_px, self._pad_top_px

    def _floor_y(self) -> int:
        # 让猫猫脚底稳稳贴在任务栏上沿，绝不沉入任务栏区域（最多留 4px 透明边贴合）
        sr = self._screen_rect()
        return sr.bottom() - self._win_h_px + 4

    def _clamp_pos(self, x: int, y: int, sr: QRect | None = None) -> tuple[int, int]:
        sr = sr or self._screen_rect()
        min_x = sr.left() - self._pad_x_px
        max_x = max(min_x, sr.right() - self._win_w_px + self._pad_x_px)
        min_y = sr.top() - self._pad_top_px
        max_y = max(min_y, self._floor_y())
        return max(min_x, min(x, max_x)), max(min_y, min(y, max_y))

    def _enforce_geometry_bounds(self, sr: QRect | None = None) -> None:
        """每帧防越界与防跨屏异 DPI 尺寸畸变护栏：绝不允许沉到任务栏下方或卡在屏外。"""
        if self.width() != self._win_w_px or self.height() != self._win_h_px:
            self.resize(self._win_w_px, self._win_h_px)
        if self.state in ("handover", "climb_left", "climb_right"):
            return
        sr = sr or self._screen_rect()
        cx, cy = self._clamp_pos(self.x(), self.y(), sr)
        if cx != self.x() or cy != self.y():
            self.move(cx, cy)

    def _on_topmost_tick(self) -> None:
        if not self.isVisible() or self._dragging:
            return
        if QApplication.activePopupWidget() is not None or QApplication.activeModalWidget() is not None:
            return
        _ensure_win32_topmost(self)
        if self._partner_win is not None and self._partner_win.isVisible():
            _ensure_win32_topmost(self._partner_win)

    def _cancel_handover(self) -> None:
        """若交接班中途被新动作/召回打断，立刻清理临时伴侣猫窗并恢复满不透明度。"""
        if self._partner_win is not None:
            try:
                self._partner_win.close()
                self._partner_win.deleteLater()
            except Exception:
                pass
            self._partner_win = None
        if self.state == "handover":
            self._handover_stage = ""
            self._handover_tick = 0
        if self.windowOpacity() < 0.99:
            self.setWindowOpacity(1.0)

    def recall_to_center(self) -> None:
        """救命召回：无论猫猫卡在角落还是被窗口挡住，立刻拉回主屏底沿正中并置顶！"""
        self._cancel_handover()
        self._dragging = False
        self._surface_top_y = None
        self._clear_motion()
        self.setWindowOpacity(1.0)
        if self.width() != self._win_w_px or self.height() != self._win_h_px:
            self.resize(self._win_w_px, self._win_h_px)
        sr = self._screen_rect()
        nx = sr.left() + (sr.width() - self._win_w_px) // 2
        ny = self._floor_y()
        self.move(nx, ny)
        self.show()
        self.raise_()
        _ensure_win32_topmost(self)
        self.play_action("24", state="fun", duration=2.4, flip_x=False, play_sound=True, max_sound_sec=2.2)
        if self._persist_config:
            self.store.data["pos_x"] = self.x()
            self.store.data["pos_y"] = self.y()
            self.store.save()

    def _apply_size(self, initial: bool = False) -> None:
        scale = int(self.store.data.get("scale_percent", 100)) / 100.0
        sprite_size = int(208 * scale)
        # 透明左右与顶部气口：让敲键盘时键盘两侧飘起的音符、字母与符号完全不裁边，
        # 且透明像素在 Windows 下自动穿透，绝不挡住桌面点击！
        pad_x = int(44 * scale)
        pad_top = int(20 * scale)
        self._sprite_size_px = sprite_size
        self._pad_x_px = pad_x
        self._pad_top_px = pad_top
        win_w = sprite_size + pad_x * 2
        win_h = sprite_size + pad_top
        self._win_w_px = win_w
        self._win_h_px = win_h
        old_bottom = self.y() + self.height() if not initial else 0
        old_cx = self.x() + self.width() // 2 if not initial else 0
        self.resize(win_w, win_h)

        sr = self._screen_rect()
        min_x = sr.left() - pad_x
        max_x = sr.right() - win_w + pad_x
        if initial:
            sx = self.store.data.get("pos_x")
            sy = self.store.data.get("pos_y")
            if isinstance(sx, int) and isinstance(sy, int):
                nx = max(min_x, min(sx, max_x))
                ny = max(sr.top() - pad_top, min(sy, self._floor_y()))
                self.move(nx, ny)
            else:
                self.move(sr.right() - sprite_size - pad_x - 80, self._floor_y())
        else:
            nx = max(min_x, min(old_cx - win_w // 2, max_x))
            ny = min(self._floor_y(), max(sr.top() - pad_top, old_bottom - win_h))
            self.move(nx, ny)

    def _reload_if_assets_changed(self) -> None:
        """制作器同步进新动作后自动热重载，不用重启就能在右键菜单与随机池里看到新动作和音效。"""
        sig = self.assets.dir_signature()
        if sig != self._last_assets_sig:
            self._last_assets_sig = sig
            self.assets.reload()
            self.mouse_desk._parts_cache.clear()
            self._fun_bag.clear()
            if hasattr(self, "tray"):
                self._refresh_tray_menu()

    # ---------- 动作 ＋ 原声统一调度 ----------

    def play_action(
        self,
        action_id: str,
        *,
        state: str = "fun",
        duration: float = 0.0,
        flip_x: bool | None = None,
        play_sound: bool | None = None,
        loop_sound: bool = False,
        max_sound_sec: float | None = None,
        frame_ms: int | None = None,
    ) -> None:
        resolved = self.assets.resolve_action_id(self.pet_name, action_id)
        changed = (resolved != self.action_id) or (flip_x is not None and flip_x != self.flip_x)
        self.action_id = resolved
        self.state = state
        if flip_x is not None:
            self.flip_x = flip_x
        if changed:
            self.frame_idx = 0

        default_ms = ACTION_INFO.get(resolved, (resolved, 65, True))[1]
        self._anim_timer.setInterval(frame_ms if frame_ms is not None else default_ms)

        if duration > 0:
            self.state_until = time.monotonic() + duration
        else:
            self.state_until = 0.0

        # 决定是否播放该动作的真实原声 WAV
        should_sound = ACTION_INFO.get(resolved, (resolved, 65, True))[2] if play_sound is None else play_sound
        if should_sound:
            self.sound.play_action(
                self.pet_name,
                resolved,
                loop=loop_sound,
                max_seconds=max_sound_sec,
                force=changed,
            )
            self._typing_sound_playing = loop_sound and resolved == "21"
        elif self._typing_sound_playing and resolved != "21":
            self.sound.stop()
            self._typing_sound_playing = False

        self.update()

    # ---------- 爆款零成本 3 大互动：听歌摇头蹦迪 / 潜行飞扑抓鼠标 / 防偷窥捂脸不看 ----------

    def trigger_music_dance(self, duration: float = 7.6) -> None:
        """① 🎧 听歌摇头蹦迪：有真生成戴耳机动作则播真动作，否则用 120BPM 超萌大眼戴耳机摇摆＋音符＋轻快电音！"""
        self._cancel_handover()
        self._clear_motion()
        self._enforce_geometry_bounds()
        self.sound.stop()
        self._typing_sound_playing = False
        now = time.monotonic()
        self._music_started_at = now
        self._music_last_note_at = 0.0
        real_clip = next(
            (aid for aid in ("headphones_dance", "cat_headphones_dance") if self.assets.has_action(self.pet_name, aid)),
            None,
        )
        if real_clip is None:
            for aid, _ in self.assets.list_custom_actions(self.pet_name):
                if any(k in aid.lower() for k in ("headphone", "earphone", "headset", "music_dance")):
                    real_clip = aid
                    break
        self._music_uses_real_clip = real_clip is not None
        if real_clip is not None:
            self.play_action(real_clip, state="music_dance", duration=duration, flip_x=False, play_sound=True, max_sound_sec=duration)
            if self.assets.get_sound_path(self.pet_name, real_clip) is None:
                self.sound.play_music_groove()
        else:
            self.state = "music_dance"
            self.action_id = "18"
            self.state_until = now + duration
            self.sound.play_music_groove()
        self.typing_fx.spawn_music_notes()
        self.update()

    def trigger_stalk_cursor(self) -> None:
        """② 🐾 潜行飞扑抓鼠标：16 压低潜行瞄准 → 17_04 撒欢飞扑冲刺 → 抓到光标抬头喵叫＋心形庆祝！"""
        self._cancel_handover()
        self._clear_motion()
        self._enforce_geometry_bounds()
        self.sound.stop()
        self._typing_sound_playing = False
        now = time.monotonic()
        cursor_x = QCursor.pos().x()
        cx = self.x() + self.width() // 2
        go_right = cursor_x >= cx
        self._stalk_stage = "stalk"
        self._stalk_stage_until = now + 1.45
        self.vx = 2.0 if go_right else -2.0
        self.play_action("16", state="stalk_cursor", duration=6.0, flip_x=go_right, play_sound=False, frame_ms=50)

    def _step_stalk_cursor(self, sr: QRect) -> None:
        now = time.monotonic()
        cursor_x = QCursor.pos().x()
        cx = self.x() + self.width() // 2
        dx = cursor_x - cx
        go_right = dx >= 0
        pad_x = self._pad_x_px
        min_x = sr.left() - pad_x
        max_x = sr.right() - self.width() + pad_x

        if self._stalk_stage == "stalk":
            self.flip_x = go_right
            self.vx = 2.1 if go_right else -2.1
            nx = max(min_x, min(max_x, int(round(self.x() + self.vx))))
            self.move(nx, self.y())
            if now >= self._stalk_stage_until or abs(dx) < 55:
                self._stalk_stage = "sprint"
                self._stalk_stage_until = now + 1.85
                self.vx = 7.4 if go_right else -7.4
                self.play_action("17_04", state="stalk_cursor", duration=4.5, flip_x=go_right, play_sound=True, max_sound_sec=2.2, frame_ms=34)
        elif self._stalk_stage == "sprint":
            self.flip_x = go_right
            self.vx = 7.4 if go_right else -7.4
            nx = max(min_x, min(max_x, int(round(self.x() + self.vx))))
            self.move(nx, self.y())
            if abs(cursor_x - (nx + self.width() // 2)) <= 44 or now >= self._stalk_stage_until:
                self._stalk_stage = "pounce"
                self._stalk_stage_until = now + 2.2
                self._clear_motion()
                self.play_action("24", state="stalk_cursor", duration=2.2, flip_x=False, play_sound=True, max_sound_sec=2.1, frame_ms=56)
                self.typing_fx.spawn_celebration_burst()
        elif self._stalk_stage == "pounce":
            if now >= self._stalk_stage_until:
                self._stalk_stage = ""
                self.play_action("08_02", state="idle", duration=2.5, flip_x=False, play_sound=False)

    def trigger_privacy_cover(self) -> None:
        """③ 🙈 防偷窥捂脸不看（支持全局 Ctrl+Shift+H 老板键）：先抬爪捂住眼睛假装没看见，再偷偷暗中观察一眼！"""
        if self.state == "privacy_cover":
            self._cover_stage = ""
            self.sound.stop()
            self.play_action("08_02", state="idle", duration=2.0, flip_x=False, play_sound=False)
            return
        self._cancel_handover()
        self._clear_motion()
        self._enforce_geometry_bounds()
        self.sound.stop()
        self._typing_sound_playing = False
        now = time.monotonic()
        self._cover_stage = "cover"
        self._cover_stage_until = now + 3.8
        cover_act = "02" if self.assets.has_action(self.pet_name, "02") else "11_02"
        self.play_action(cover_act, state="privacy_cover", duration=6.2, flip_x=False, play_sound=True, max_sound_sec=2.4, frame_ms=66)

    def _poll_boss_hotkey(self) -> bool:
        """安全无钩子检测全局 Ctrl+Shift+H 防偷窥捂脸快捷键。"""
        u32 = self.key_poller._user32
        if u32 is None:
            return False
        ctrl = bool(u32.GetAsyncKeyState(0x11) & 0x8000)
        shift = bool(u32.GetAsyncKeyState(0x10) & 0x8000)
        h_key = bool(u32.GetAsyncKeyState(0x48) & 0x8000)
        down = ctrl and shift and h_key
        just_pressed = down and not self._prev_boss_hotkey_down
        self._prev_boss_hotkey_down = down
        return just_pressed

    def trigger_random_fun(self) -> None:
        """双击或右键触发：洗牌袋轮播所有真实动作（含用户在制作器新加的动作）+ 原声！"""
        if not self._fun_bag:
            pool = [a for a in FUN_ACTION_POOL if self.assets.has_action(self.pet_name, a)]
            pool.extend(aid for aid, _ in self.assets.list_custom_actions(self.pet_name))
            self._fun_bag = pool or ["24", "13", "07_02"]
            random.shuffle(self._fun_bag)

        aid = self._fun_bag.pop()
        self._cancel_handover()
        self._clear_motion()
        self._enforce_geometry_bounds()
        self.play_action(aid, state="fun", duration=3.8, flip_x=False, play_sound=True, max_sound_sec=3.6)

    def _clear_motion(self) -> None:
        self.vx = 0.0
        self.vy = 0.0

    # ---------- 键鼠同步 ＋ 打快急眼 ＋ 空格翘后腿 ----------

    def _on_key_poll(self) -> None:
        # 全局防偷窥捂脸快捷键 Ctrl+Shift+H（即使关闭打字同步也生效）
        if self._poll_boss_hotkey():
            self.trigger_privacy_cover()
            return

        if not self.store.data.get("keyboard_sync", True):
            return
        if self._dragging or self.state in ("drag", "fall", "climb_left", "climb_right", "handover", "music_dance", "stalk_cursor", "privacy_cover"):
            return

        vks = self.key_poller.poll_pressed_vks()
        now = time.monotonic()

        if vks:
            self._manual_action_until = 0.0
            self._last_typing_at = now
            self._recent_key_times.extend([now] * len(vks))
            self._recent_key_times = [t for t in self._recent_key_times if now - t <= 2.6]

            # 正在急眼生气或刚翘完后腿期间不立刻打断，让表情演完
            if self.state in ("rage", "kick") and now < self.state_until:
                return

            # 1. 打快急眼彩蛋：2.6 秒内狂敲 >= 18 下 → 猫猫急眼停手抗议喵叫 / 背对！
            if len(self._recent_key_times) >= 18 and now >= self._rage_cooldown_until:
                self._recent_key_times.clear()
                self._rage_cooldown_until = now + 10.0
                self._clear_motion()
                self.sound.stop()
                self._typing_sound_playing = False
                rage_act = random.choice(("24", "26_02"))
                self.play_action(
                    rage_act,
                    state="rage",
                    duration=3.2,
                    flip_x=False,
                    play_sound=True,
                    max_sound_sec=3.0,
                )
                return

            # 2. 空格/回车意外神动作：每敲约 7 次空格或回车，突然伸后腿弹贝斯 1.1 秒！
            if 0x20 in vks or 0x0D in vks:
                self._space_enter_count += 1
                if self._space_enter_count >= 7 and self.assets.has_action(self.pet_name, "10_02"):
                    self._space_enter_count = 0
                    self._clear_motion()
                    self.sound.stop()
                    self._typing_sound_playing = False
                    self.play_action(
                        "10_02",
                        state="kick",
                        duration=1.15,
                        flip_x=False,
                        play_sound=True,
                        max_sound_sec=1.1,
                        frame_ms=36,
                    )
                    return

            # 3. 实时同步拍键盘：打得越快，猫爪拍得越快 ＋ 键盘两侧缤纷飘起音符/字母/符号！
            self._clear_motion()
            self.typing_fx.spawn_for_vks(vks, burst_intensity=len(self._recent_key_times))
            speed_ms = max(24, 52 - len(self._recent_key_times) * 2)
            if self.state != "typing":
                self.play_action(
                    "21",
                    state="typing",
                    duration=0.0,
                    flip_x=False,
                    play_sound=True,
                    loop_sound=True,
                    max_sound_sec=2.6,  # 取前 2.6 秒最清脆纯机械键盘哒哒声循环
                    frame_ms=speed_ms,
                )
            else:
                self._anim_timer.setInterval(speed_ms)
                self.update()
        else:
            # 停打超过 0.95 秒 → 立刻停敲键盘与敲击声，自然揣手休息
            if self.state == "typing" and (now - self._last_typing_at) > 0.95:
                if self._typing_sound_playing:
                    self.sound.stop()
                    self._typing_sound_playing = False
                self.play_action("08_02", state="idle", duration=2.5, flip_x=False, play_sound=False)

        # ---------- 实时同步「坐那用鼠标」（跟随鼠标移动 ＋ 左右键点击咔嗒声） ----------
        if not self.store.data.get("mouse_sync", True):
            return
        if self._dragging or self.state in ("drag", "fall", "climb_left", "climb_right", "handover", "typing", "rage", "kick", "sulk", "pet", "music_dance", "stalk_cursor", "privacy_cover"):
            return

        nx, ny, moved, l_down, r_down, l_click, r_click = self.mouse_poller.poll(self._screen_rect())
        self._mouse_nx, self._mouse_ny = nx, ny
        self._mouse_l_down, self._mouse_r_down = l_down, r_down
        self._mouse_smooth_nx += (nx - self._mouse_smooth_nx) * 0.55
        self._mouse_smooth_ny += (ny - self._mouse_smooth_ny) * 0.55

        # 如果鼠标正在猫猫自己窗口上点/划，留给摸头/拖动/右键交互，不误切用鼠标
        on_self = self.underMouse()
        active_mouse = (not on_self) and (moved >= 14.0 or l_click or r_click)

        if active_mouse:
            self._last_mouse_active_at = now
            # 切入「坐那用鼠标」状态（正在自动巡查/发呆/刚演完动作时立刻坐下跟你一起用鼠标；
            # 但绝不抢断用户刚从右键菜单手动点出的「任务栏小跑/潜行摇摆/任务栏漫步」等表演！）
            if (
                self.state != "mouse_use"
                and now >= self._manual_action_until
                and (self.state in ("idle", "walk", "run", "stalk") or now >= self.state_until)
            ):
                self._clear_motion()
                if self._typing_sound_playing:
                    self.sound.stop()
                    self._typing_sound_playing = False
                self.play_action("01", state="mouse_use", duration=0.0, flip_x=False, play_sound=False, frame_ms=75)

            if self.state == "mouse_use":
                if l_click:
                    self.sound.play_mouse_click("left")
                elif r_click:
                    self.sound.play_mouse_click("right")
                self.update()
        elif self.state == "mouse_use":
            # 演示模式或鼠标刚停下来 2.6 秒内保持平滑更新，超时后自然回归自由猫猫状态
            if now < self._mouse_demo_until or (now - self._last_mouse_active_at) <= 2.6:
                if l_click and not on_self:
                    self.sound.play_mouse_click("left")
                elif r_click and not on_self:
                    self.sound.play_mouse_click("right")
                self.update()
            else:
                self.play_action("08_02", state="idle", duration=2.5, flip_x=False, play_sound=False)

    # ---------- 完整桌面物理循环（任务栏 / 窗口顶边 / 爬左右墙 / 抛扔落体） ----------

    def _on_physics_tick(self) -> None:
        now = time.monotonic()

        # 推进键盘两侧飘浮音符/字母/符号粒子（右键试看 21 快速敲键盘时也同步飘出）
        if self.action_id == "21" and self.state == "fun" and (now - self._last_demo_fx_at) >= 0.22:
            self._last_demo_fx_at = now
            self.typing_fx.spawn_demo_pulse()

        # ① 听歌摇头蹦迪实时节拍驱动（120 BPM 踩点飘音符，到点自动停音乐）
        if self.state == "music_dance":
            if self.state_until > 0 and now >= self.state_until:
                self.sound.stop()
                self.play_action("08_02", state="idle", duration=2.5, flip_x=False, play_sound=False)
            else:
                if (now - self._music_last_note_at) >= 0.50:
                    self._music_last_note_at = now
                    self.typing_fx.spawn_music_notes()
                self.typing_fx.step(0.03)
                self.update()
                return

        # ③ 防偷窥捂脸不看两段演出（先抬爪捂脸 → 再暗中观察偷瞄一眼！）
        if self.state == "privacy_cover":
            if self._cover_stage == "cover" and now >= self._cover_stage_until:
                self._cover_stage = "peek"
                self._cover_stage_until = now + 2.2
                self.play_action("18", state="privacy_cover", duration=2.2, flip_x=False, play_sound=False, frame_ms=68)
            elif self._cover_stage == "peek" and now >= self._cover_stage_until:
                self._cover_stage = ""
                self.play_action("08_02", state="idle", duration=2.2, flip_x=False, play_sound=False)

        if self.typing_fx.step(0.03):
            self.update()

        # 双猫同屏交接推进
        if self.state == "handover":
            self._step_handover()
            return

        sr = self._screen_rect()
        floor_y = self._floor_y()
        pad_x = self._pad_x_px

        if self._dragging:
            # 防止拖动中途切窗/被拦截导致松手事件丢失、永久卡死在 drag 状态
            u32 = self.key_poller._user32
            if u32 is not None and not (u32.GetAsyncKeyState(0x01) & 0x8000):
                self._dragging = False
                self._enforce_geometry_bounds(sr)
                if self.y() < floor_y - 6:
                    self.vx, self.vy = 0.0, 1.0
                    self.play_action("14_03", state="fall", play_sound=False)
                else:
                    self.move(self.x(), floor_y)
                    self._clear_motion()
                    self.play_action("08_02", state="idle", duration=2.0, flip_x=False, play_sound=False)
            return

        # 每帧硬护栏：防异 DPI 尺寸畸变 + 防任何状态沉入任务栏下方或移出屏幕可见区
        self._enforce_geometry_bounds(sr)

        # ② 潜行飞扑抓鼠标物理推进
        if self.state == "stalk_cursor":
            self._step_stalk_cursor(sr)
            return

        # 1. 自由落体 & 抛扔物理（松手后可稳稳落到下方打开的软件窗口顶上或任务栏）
        if self.state == "fall":
            prev_bottom = self.y() + self.height()
            self.vy = min(24.0, self.vy + 1.15)
            self.vx *= 0.97
            nx = int(round(self.x() + self.vx))
            ny = int(round(self.y() + self.vy))

            # 撞左右屏幕边缘反弹
            if nx <= sr.left() - pad_x:
                nx = sr.left() - pad_x
                self.vx = abs(self.vx) * 0.45
            elif nx >= sr.right() - self.width() + pad_x:
                nx = sr.right() - self.width() + pad_x
                self.vx = -abs(self.vx) * 0.45

            # 下落时检测是否刚好落到某个打开窗口的顶部边框上
            if self.vy > 0:
                landed_ledge = self._find_landing_window(nx, prev_bottom, ny + self.height(), sr)
                if landed_ledge is not None:
                    foot_offset = int(self._sprite_size_px * 0.05)
                    self.move(nx, landed_ledge.top() - self.height() + foot_offset)
                    self._surface_top_y = self.y()
                    self._surface_left_x = landed_ledge.left()
                    self._surface_right_x = landed_ledge.right()
                    self._clear_motion()
                    self.play_action("08_02", state="idle", duration=2.5, flip_x=False, play_sound=False)
                    return

            # 落到任务栏地面
            if ny >= floor_y:
                self.move(nx, floor_y)
                self._surface_top_y = None
                self._clear_motion()
                self.play_action("08_02", state="idle", duration=2.2, flip_x=False, play_sound=False)
                return

            self.move(nx, ny)
            return

        # 2. 爬屏幕左右侧边墙
        if self.state in ("climb_left", "climb_right"):
            ny = self.y() - 3
            min_y = sr.top() + int(sr.height() * 0.16)
            if ny <= min_y or (self.state_until > 0 and now >= self.state_until):
                # 爬到一定高度后调皮跃下自由落体！
                self.vx = 5.5 if self.state == "climb_left" else -5.5
                self.vy = -5.0
                self.play_action("14_03", state="fall", flip_x=(self.vx > 0), play_sound=False)
                return
            self.move(self.x(), ny)
            return

        # 3. 任务栏 / 窗口顶边 漫步、小跑、潜行
        if self.state in ("walk", "run", "stalk"):
            nx = int(round(self.x() + self.vx))
            min_x = (
                (self._surface_left_x - pad_x)
                if self._surface_top_y is not None and self._surface_left_x is not None
                else (sr.left() - pad_x)
            )
            max_x = (
                (self._surface_right_x - self.width() + pad_x)
                if self._surface_top_y is not None and self._surface_right_x is not None
                else (sr.right() - self.width() + pad_x)
            )
            max_x = max(min_x, max_x)

            # 碰到左墙或右墙：在任务栏上有机会顺势爬墙！
            if nx <= min_x:
                nx = min_x
                if self._surface_top_y is None and random.random() < 0.45 and self.assets.has_action(self.pet_name, "28_03"):
                    self.move(sr.left() - pad_x - int(self._sprite_size_px * 0.12), self.y())
                    self._clear_motion()
                    self.play_action("28_03", state="climb_left", duration=random.uniform(2.8, 4.8), flip_x=False, play_sound=True)
                    return
                self.vx = abs(self.vx)
                self.flip_x = True
            elif nx >= max_x:
                nx = max_x
                if self._surface_top_y is None and random.random() < 0.45 and self.assets.has_action(self.pet_name, "28_03"):
                    self.move(sr.right() - self.width() + pad_x + int(self._sprite_size_px * 0.12), self.y())
                    self._clear_motion()
                    self.play_action("28_03", state="climb_right", duration=random.uniform(2.8, 4.8), flip_x=True, play_sound=True)
                    return
                self.vx = -abs(self.vx)
                self.flip_x = False

            self.move(nx, self.y())

            # 若原本站在某软件窗口顶部，定时确认该窗口是否还在；不在就自然掉落任务栏
            if self._surface_top_y is not None and random.random() < 0.08:
                if not self._is_still_supported_by_window(sr):
                    self._surface_top_y = None
                    self.vx = 0.0
                    self.vy = 1.0
                    self.play_action("14_03", state="fall", play_sound=False)

    def _find_landing_window(self, nx: int, prev_bottom: int, cur_bottom: int, sr: QRect) -> QRect | None:
        ignore = {int(self.winId())}
        if self._partner_win is not None:
            ignore.add(int(self._partner_win.winId()))
        center_x = nx + self.width() // 2
        for wrect in enumerate_visible_window_ledges(ignore, sr):
            if wrect.left() + 24 <= center_x <= wrect.right() - 24:
                if prev_bottom - 20 <= wrect.top() <= cur_bottom + 18:
                    return wrect
        return None

    def _is_still_supported_by_window(self, sr: QRect) -> bool:
        ignore = {int(self.winId())}
        center_x = self.x() + self.width() // 2
        foot_y = self.y() + self.height() - int(self._sprite_size_px * 0.05)
        for wrect in enumerate_visible_window_ledges(ignore, sr):
            if wrect.left() <= center_x <= wrect.right() and abs(wrect.top() - foot_y) <= 22:
                self._surface_left_x = wrect.left()
                self._surface_right_x = wrect.right()
                return True
        return False

    # ---------- 自主巡查与鲜活动作决策 ----------

    def _on_ai_tick(self) -> None:
        self._reload_if_assets_changed()
        now = time.monotonic()
        if self._dragging or self.state in ("drag", "fall", "climb_left", "climb_right", "typing", "mouse_use", "handover", "music_dance", "stalk_cursor", "privacy_cover"):
            return

        # 若当前临时动作已到时，回到自然状态
        if self.state_until > 0 and now < self.state_until:
            return

        if self.state in ("rage", "kick", "sulk", "pet", "fun"):
            self.play_action("08_02", state="idle", duration=random.uniform(3.0, 6.0), flip_x=False, play_sound=False)
            return

        # 自由巡查关闭时，安静蹲在当前位置偶尔做小动作
        if not self.store.data.get("roam_enabled", True):
            if random.random() < 0.16:
                act = random.choice(PASSIVE_IDLE_POOL)
                self.play_action(act, state="idle", duration=random.uniform(4.0, 7.0), flip_x=False, play_sound=False)
            return

        # 检查鼠标是否就在任务栏附近：偶尔潜行飞扑抓鼠标，或好奇走近闻鼠标！
        cursor = QCursor.pos()
        sr = self._screen_rect()
        if self._surface_top_y is None and abs(cursor.y() - (self.y() + self.height() // 2)) < 150:
            dx = cursor.x() - (self.x() + self.width() // 2)
            if 100 < abs(dx) < 420 and random.random() < 0.14:
                self.trigger_stalk_cursor()
                return
            if 90 < abs(dx) < 360 and random.random() < 0.18:
                go_right = dx > 0
                self.vx = 3.2 if go_right else -3.2
                self.play_action("15_03", state="walk", duration=min(3.0, abs(dx) / 95.0), flip_x=go_right, play_sound=False)
                return

        # 随机巡查/跑酷/整活行为选择（完全还原活猫在桌面到处晃的乐趣）
        roll = random.random()
        if roll < 0.34:
            # 任务栏/窗顶漫步
            go_right = random.choice((True, False))
            self.vx = 2.4 if go_right else -2.4
            self.play_action("15_03", state="walk", duration=random.uniform(3.0, 6.5), flip_x=go_right, play_sound=False)
        elif roll < 0.50:
            # 突然撒欢小跑（带轻快脚步声）
            go_right = random.choice((True, False))
            self.vx = 5.4 if go_right else -5.4
            self.play_action("17_04", state="run", duration=random.uniform(2.0, 4.0), flip_x=go_right, play_sound=True, max_sound_sec=2.8)
        elif roll < 0.60:
            # 低身潜行摇屁股
            go_right = random.choice((True, False))
            self.vx = 1.6 if go_right else -1.6
            self.play_action("16", state="stalk", duration=random.uniform(2.6, 4.5), flip_x=go_right, play_sound=False)
        elif roll < 0.78:
            # 来一个好玩真动作（偶尔带声，比如钻纸箱、伸懒腰、打滚、捂脸睡、叼羽毛球）
            self._clear_motion()
            act = random.choice(FUN_ACTION_POOL)
            allow_sound = act in ("13", "24", "06_02", "23", "25_03", "07_02") and random.random() < 0.65
            self.play_action(act, state="fun", duration=random.uniform(3.2, 5.2), flip_x=False, play_sound=allow_sound, max_sound_sec=3.5)
        else:
            # 安静休息揣手/洗脸/打盹
            self._clear_motion()
            act = random.choice(PASSIVE_IDLE_POOL)
            self.play_action(act, state="idle", duration=random.uniform(4.5, 8.0), flip_x=False, play_sound=False)

    # ---------- 双猫真动画交接（仅当用户有 2 只真动画宠物时） ----------

    def trigger_real_handover(self, target_pet: str | None = None) -> None:
        pets = self.assets.list_pets()
        others = [p for p in pets if p != self.pet_name]
        if not others:
            QMessageBox.information(
                self,
                "双猫交接班",
                "当前只有「苗苗」一只真动作猫。\n\n"
                "先点右键 →「➕ 导入第 2 只猫真动作包」或打开制作器给家里第 2 只猫生成真动作，\n"
                "就能让两只真动画猫同屏跑出来交接班啦！",
            )
            return

        next_pet = target_pet if target_pet in others else others[0]
        self._cancel_handover()
        self._clear_motion()
        self.state = "handover"
        self._handover_stage = "approach"
        self._handover_tick = 0
        self._handover_next_pet = next_pet
        sr = self._screen_rect()
        hx, hy = self._clamp_pos(self.x(), self._floor_y(), sr)
        # 若太靠屏幕左沿，给接班猫留出左侧跑入空间
        hx = max(sr.left() + int(self._sprite_size_px * 0.8), hx)
        self._handover_home = QPoint(hx, hy)
        self.move(self._handover_home)
        self.setWindowOpacity(1.0)

        self._partner_win = PartnerRealCatWindow(self.assets, next_pet, self._sprite_size_px)
        self._partner_win.move(max(sr.left() - 20, self._handover_home.x() + self._pad_x_px - 340), self._handover_home.y() + self._pad_top_px)
        self._partner_win.set_pose("17_04", flip_x=True)
        self._partner_win.show()
        _ensure_win32_topmost(self)
        _ensure_win32_topmost(self._partner_win)

        self.play_action("05", state="handover", flip_x=False, play_sound=False)
        self.sound.play_action(next_pet, "17_04", max_seconds=1.6, force=True)

    def _step_handover(self) -> None:
        if self._partner_win is None:
            self.state = "idle"
            self.setWindowOpacity(1.0)
            return
        self._handover_tick += 1
        sr = self._screen_rect()
        partner_y = self._handover_home.y() + self._pad_top_px
        partner_home_x = self._handover_home.x() + self._pad_x_px
        if self._handover_stage == "approach":
            target_x = partner_home_x - int(self._sprite_size_px * 0.72)
            px = self._partner_win.x()
            if px < target_x:
                self._partner_win.move(min(target_x, px + max(7, int((target_x - px) * 0.16))), partner_y)
            else:
                self._handover_stage = "duet"
                self._handover_tick = 0
                self._partner_win.set_pose("24", flip_x=True)
                self.play_action("24", state="handover", flip_x=False, play_sound=True, max_sound_sec=2.2)
        elif self._handover_stage == "duet":
            # 交接对唱：前半段原猫喵叫交代工作，后半段接班猫用自己的真实原声喵叫回应接班！
            if self._handover_tick == 34:
                self.sound.play_action(self._handover_next_pet, "24", max_seconds=2.2, force=True)
            if self._handover_tick >= 76:
                self._handover_stage = "leave"
                self._handover_tick = 0
                self._partner_win.set_pose("15_03", flip_x=True)
                self.play_action("17_04", state="handover", flip_x=True, play_sound=True, max_sound_sec=1.5)
        elif self._handover_stage == "leave":
            # 退场滑行严格锁在主屏右沿内并丝滑淡出，严禁冲进右侧 125% DPI 副屏触发 WM_DPICHANGED 尺寸错乱！
            max_leave_x = max(self._handover_home.x(), sr.right() - self._win_w_px + self._pad_x_px)
            nx = min(max_leave_x, self.x() + 14)
            self.move(nx, self._handover_home.y())
            fade = max(0.0, 1.0 - max(0, self._handover_tick - 14) / 20.0)
            self.setWindowOpacity(fade)
            px = self._partner_win.x()
            if px < partner_home_x:
                self._partner_win.move(min(partner_home_x, px + 9), partner_y)
            if self._handover_tick >= 36:
                self.pet_name = self._handover_next_pet
                self._fun_bag.clear()
                self.setWindowOpacity(1.0)
                if self.width() != self._win_w_px or self.height() != self._win_h_px:
                    self.resize(self._win_w_px, self._win_h_px)
                self.move(self._handover_home)
                if self._persist_config:
                    self.store.data["active_pet"] = self.pet_name
                    self.store.data["pos_x"] = self.x()
                    self.store.data["pos_y"] = self.y()
                    self.store.save()
                self._partner_win.close()
                self._partner_win.deleteLater()
                self._partner_win = None
                self._refresh_tray_menu()
                _ensure_win32_topmost(self)
                self.play_action("06_02", state="fun", duration=2.4, flip_x=False, play_sound=True, max_sound_sec=2.2)

    # ---------- 动画帧渲染 ----------

    def _on_anim_tick(self) -> None:
        frames = self.assets.get_frames(self.pet_name, self.action_id, self.flip_x)
        if frames:
            self.frame_idx = (self.frame_idx + 1) % len(frames)
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        ox, oy = self._sprite_origin()
        sp = self._sprite_size_px
        if self.state == "mouse_use":
            self.mouse_desk.draw(
                p,
                self.pet_name,
                self.frame_idx,
                float(ox),
                float(oy),
                float(sp),
                self._mouse_smooth_nx,
                self._mouse_smooth_ny,
                self._mouse_l_down,
                self._mouse_r_down,
            )
            p.end()
            return
        if self.state == "music_dance" and not self._music_uses_real_clip:
            elapsed = max(0.0, time.monotonic() - self._music_started_at)
            self.music_dance.draw(p, self.pet_name, elapsed, float(ox), float(oy), float(sp))
            self.typing_fx.draw(p, float(ox), float(oy), float(sp))
            p.end()
            return
        frames = self.assets.get_frames(self.pet_name, self.action_id, self.flip_x)
        if frames:
            pm = frames[self.frame_idx % len(frames)].scaled(
                sp, sp, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            p.drawPixmap(ox + (sp - pm.width()) // 2, oy + sp - pm.height(), pm)
        self.typing_fx.draw(p, float(ox), float(oy), float(sp))
        p.end()

    # ---------- 鼠标交互：拎后脖颈/抛扔、摸头真呼噜、连戳生气、双击演动作 ----------

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.RightButton:
            self._build_menu().exec_(QCursor.pos())
            return

        if event.button() == Qt.LeftButton and self.state != "handover":
            self._dragging = True
            self._drag_offset = event.globalPos() - self.frameGeometry().topLeft()
            self._drag_start_pos = event.globalPos()
            self._drag_history = [(time.monotonic(), self.x(), self.y())]

            # 快速连戳 4 下 → 傲娇生气背对 + 喵叫抗议原声
            now = time.monotonic()
            self._click_times = [t for t in self._click_times if now - t < 1.6]
            self._click_times.append(now)
            if len(self._click_times) >= 4:
                self._click_times.clear()
                self._dragging = False
                self._clear_motion()
                self.play_action("26_02", state="sulk", duration=4.8, flip_x=False, play_sound=False)
                self.sound.play_action(self.pet_name, "24", max_seconds=1.8, force=True)

    def mouseMoveEvent(self, event) -> None:
        if self._dragging:
            moved = event.globalPos() - self._drag_start_pos
            if moved.manhattanLength() > 8:
                if self.state != "drag":
                    self._surface_top_y = None
                    # 90% 揪后脖颈拎起，10% 彩蛋钻塑料袋被拎起（全带真实原声！）
                    drag_act = "14" if random.random() < 0.12 and self.assets.has_action(self.pet_name, "14") else "14_03"
                    self.play_action(drag_act, state="drag", flip_x=False, play_sound=True, max_sound_sec=2.6)
                raw_pos = event.globalPos() - self._drag_offset
                cx, cy = self._clamp_pos(raw_pos.x(), raw_pos.y())
                self.move(cx, cy)
                now = time.monotonic()
                self._drag_history.append((now, cx, cy))
                self._drag_history = [item for item in self._drag_history if now - item[0] <= 0.18]
            return

        # 轻抚猫头左右来回 3 次 → 贴脸蹭屏 / 舒适踩奶 ＋ 真实呼噜呼噜原声！
        if self.state in ("handover", "drag", "fall", "climb_left", "climb_right"):
            return
        ox, oy = self._sprite_origin()
        sp = self._sprite_size_px
        head_rect = QRect(ox + int(sp * 0.18), oy + int(sp * 0.08), int(sp * 0.64), int(sp * 0.48))
        if head_rect.contains(event.pos()):
            cx = float(event.pos().x())
            if self._pet_last_x is not None:
                dx = cx - self._pet_last_x
                if abs(dx) >= 7:
                    cur_dir = 1 if dx > 0 else -1
                    if self._pet_last_dir != 0 and cur_dir != self._pet_last_dir:
                        now = time.monotonic()
                        self._pet_reversals = [t for t in self._pet_reversals if now - t < 1.5]
                        self._pet_reversals.append(now)
                        if len(self._pet_reversals) >= 3:
                            self._pet_reversals.clear()
                            self._pet_toggle += 1
                            self._clear_motion()
                            act = "07_02" if self._pet_toggle % 2 == 1 else "09"
                            self.play_action(act, state="pet", duration=3.6, flip_x=False, play_sound=False)
                            # 摸头一律播温暖真实呼噜声 sound_07_02.wav！
                            self.sound.play_action(self.pet_name, "07_02", max_seconds=3.5, force=True)
                    self._pet_last_dir = cur_dir
                    self._pet_last_x = cx
            else:
                self._pet_last_x = cx

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._dragging:
            self._dragging = False
            moved = event.globalPos() - self._drag_start_pos
            if moved.manhattanLength() > 8:
                # 计算抛扔初速度，进入真实重力落体
                if len(self._drag_history) >= 2:
                    t0, x0, y0 = self._drag_history[0]
                    t1, x1, y1 = self._drag_history[-1]
                    dt = max(0.03, t1 - t0)
                    self.vx = max(-18.0, min(18.0, (x1 - x0) / dt * 0.032))
                    self.vy = max(-16.0, min(10.0, (y1 - y0) / dt * 0.032))
                else:
                    self.vx, self.vy = 0.0, 1.0

                if self.y() < self._floor_y() - 6 or abs(self.vx) > 2.5 or self.vy < -2.0:
                    self.play_action("14_03", state="fall", flip_x=(self.vx > 0), play_sound=False)
                else:
                    cx, cy = self._clamp_pos(self.x(), self._floor_y())
                    self.move(cx, cy)
                    self._clear_motion()
                    self.play_action("08_02", state="idle", duration=2.0, flip_x=False, play_sound=False)
                if self._persist_config:
                    sx, sy = self._clamp_pos(self.x(), self.y())
                    self.store.data["pos_x"] = sx
                    self.store.data["pos_y"] = sy
                    self.store.save()

    def leaveEvent(self, _event) -> None:
        self._pet_last_x = None
        self._pet_last_dir = 0

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.state != "handover":
            self.trigger_random_fun()

    # ---------- 极简右键菜单与托盘 ----------

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(self)
        self._tray_menu: QMenu | None = None
        icon_path = Path(REAL_PROJECT_DIR) / "web_demo" / "assets" / "meomeo.ico"
        if icon_path.is_file():
            self.tray.setIcon(QIcon(str(icon_path)))
        else:
            self.tray.setIcon(QIcon(self.assets.get_portrait(self.pet_name)))
        self.tray.setToolTip("MeoMeo 真猫桌宠（30帧动画＋原声）")
        self._refresh_tray_menu()
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _refresh_tray_menu(self) -> None:
        """重建并绑定托盘右键菜单，确保切猫、新增动作、改开关后托盘与桌面右键完全同步！"""
        if not hasattr(self, "tray"):
            return
        old_menu = self._tray_menu
        new_menu = self._build_menu()
        self._tray_menu = new_menu
        self.tray.setContextMenu(new_menu)
        if old_menu is not None and old_menu is not new_menu:
            old_menu.deleteLater()

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.DoubleClick:
            self.recall_to_center()

    def _build_menu(self) -> QMenu:
        self._reload_if_assets_changed()
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background: #FFFFFF; border: 1px solid #E5DCE0; border-radius: 8px; padding: 3px; "
            "font-family: 'Microsoft YaHei UI'; font-size: 11px; color: #3A2E33; }"
            "QMenu::item { padding: 3px 10px; margin: 0px; border-radius: 5px; }"
            "QMenu::item:selected { background: #FFF0F5; color: #D9426E; }"
            "QMenu::separator { height: 1px; background: #F0E6EA; margin: 2px 6px; }"
        )

        # 1. 声音开关 & 音量
        snd_on = bool(self.store.data.get("sound_enabled", True))
        act_snd = QAction("🔊 开启猫咪原声", menu, checkable=True, checked=snd_on)
        act_snd.triggered.connect(self._toggle_sound)
        menu.addAction(act_snd)

        vol_menu = menu.addMenu("🔉 原声音量")
        cur_vol = str(self.store.data.get("volume_level", "medium"))
        for key, label in (("quiet", "轻柔"), ("medium", "适中"), ("loud", "响亮")):
            a = QAction(label, vol_menu, checkable=True, checked=(cur_vol == key))
            a.triggered.connect(lambda _=False, v=key: self._set_volume(v))
            vol_menu.addAction(a)

        # 2. 核心互动开关
        key_on = bool(self.store.data.get("keyboard_sync", True))
        act_key = QAction("⌨️ 同步敲键盘（音符飘浮＋急眼）", menu, checkable=True, checked=key_on)
        act_key.triggered.connect(self._toggle_keyboard_sync)
        menu.addAction(act_key)

        mouse_on = bool(self.store.data.get("mouse_sync", True))
        act_mouse = QAction("🖱️ 同步用鼠标（大眼跟随＋点击）", menu, checkable=True, checked=mouse_on)
        act_mouse.triggered.connect(self._toggle_mouse_sync)
        menu.addAction(act_mouse)

        roam_on = bool(self.store.data.get("roam_enabled", True))
        act_roam = QAction("🐾 满屏自由巡查 / 爬墙", menu, checkable=True, checked=roam_on)
        act_roam.triggered.connect(self._toggle_roam)
        menu.addAction(act_roam)

        menu.addSeparator()

        # 3. 紧凑双列动作面板（11px 清晰小字 + 极小行距 + 限高滚动，彻底告别拉满整屏的长菜单！）
        act_menu = menu.addMenu("🎬 演一个真动作")
        panel = QWidget(act_menu)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(4, 4, 4, 4)
        panel_layout.setSpacing(3)

        btn_style = (
            "QPushButton { text-align: left; padding: 2px 6px; border: 0; border-radius: 4px; "
            "background: transparent; color: #3A353A; font-family: 'Microsoft YaHei UI'; font-size: 11px; }"
            "QPushButton:hover { background: #F5EFF3; color: #C93A68; }"
        )
        quick_style = (
            "QPushButton { text-align: center; padding: 3px 6px; border: 1px solid #E6E0E4; border-radius: 5px; "
            "background: #F8F6F8; color: #3A333A; font-family: 'Microsoft YaHei UI'; font-size: 11px; font-weight: 600; }"
            "QPushButton:hover { background: #FFF0F5; border-color: #E38AA6; color: #C93A68; }"
        )
        custom_style = (
            "QPushButton { text-align: left; padding: 2px 6px; border: 0; border-radius: 4px; "
            "background: #F8F6F8; color: #3D353C; font-family: 'Microsoft YaHei UI'; font-size: 11px; font-weight: 600; }"
            "QPushButton:hover { background: #FFF0F5; color: #C93A68; }"
        )

        def _make_btn(text: str, callback, style: str = btn_style, tooltip: str = "") -> QPushButton:
            b = QPushButton(text)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(style)
            b.setFixedHeight(20)
            if tooltip:
                b.setToolTip(tooltip)

            def _run() -> None:
                act_menu.close()
                menu.close()
                callback()

            b.clicked.connect(_run)
            return b

        # 顶部快捷互动（含爆款 4 动作一键触发！）
        top_grid = QGridLayout()
        top_grid.setContentsMargins(0, 0, 0, 0)
        top_grid.setHorizontalSpacing(4)
        top_grid.setVerticalSpacing(2)
        top_grid.addWidget(_make_btn("🎲 随机演一个", self.trigger_random_fun, quick_style), 0, 0)
        top_grid.addWidget(_make_btn("🖱️ 同步用鼠标", self._trigger_mouse_demo, quick_style), 0, 1)
        top_grid.addWidget(_make_btn("🎧 听歌摇头蹦迪", self.trigger_music_dance, quick_style), 1, 0)
        top_grid.addWidget(_make_btn("🐾 潜行抓鼠标", self.trigger_stalk_cursor, quick_style), 1, 1)
        top_grid.addWidget(
            _make_btn("🙈 防偷窥捂脸不看 (Ctrl+Shift+H)", self.trigger_privacy_cover, quick_style),
            2,
            0,
            1,
            2,
        )
        panel_layout.addLayout(top_grid)

        # 中间双列紧凑动作网格（细滚动条 + 不裁字 + 限高不撑屏）
        scroll = QScrollArea(panel)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet(
            "QScrollArea { background: transparent; } QWidget { background: transparent; }"
            "QScrollBar:vertical { width: 6px; background: transparent; margin: 2px 0; }"
            "QScrollBar::handle:vertical { background: #E3C7D1; border-radius: 3px; min-height: 24px; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }"
        )
        grid_host = QWidget()
        grid = QGridLayout(grid_host)
        grid.setContentsMargins(0, 2, 4, 2)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)

        row_idx = 0
        custom_acts = self.assets.list_custom_actions(self.pet_name)
        if custom_acts:
            lbl_c = QLabel("✨ 自定义动作")
            lbl_c.setStyleSheet("color: #887E84; font-size: 10px; font-weight: 700; padding: 1px 4px;")
            grid.addWidget(lbl_c, row_idx, 0, 1, 2)
            row_idx += 1
            for ci, (aid, label) in enumerate(custom_acts):
                short = label.replace("云端_", "")
                disp = short if len(short) <= 8 else (short[:7] + "…")
                grid.addWidget(
                    _make_btn(f"✨ {disp}", lambda a=aid: self._trigger_named_action(a), custom_style, tooltip=label),
                    row_idx + ci // 2,
                    ci % 2,
                )
            row_idx += (len(custom_acts) + 1) // 2

        core_items = [(aid, name) for aid, name, _, _ in CORE_ACTIONS if self.assets.has_action(self.pet_name, aid)]
        if custom_acts and core_items:
            lbl_b = QLabel("🐾 内置动作")
            lbl_b.setStyleSheet("color: #8E767E; font-size: 10px; font-weight: 700; padding: 3px 4px 1px;")
            grid.addWidget(lbl_b, row_idx, 0, 1, 2)
            row_idx += 1
        for bi, (aid, name) in enumerate(core_items):
            grid.addWidget(
                _make_btn(name, lambda a=aid: self._trigger_named_action(a), btn_style, tooltip=name),
                row_idx + bi // 2,
                bi % 2,
            )
        row_idx += (len(core_items) + 1) // 2

        scroll.setWidget(grid_host)
        est_height = min(340, max(120, row_idx * 21 + 14))
        scroll.setFixedSize(264, est_height)
        panel_layout.addWidget(scroll)

        grid_action = QWidgetAction(act_menu)
        grid_action.setDefaultWidget(panel)
        act_menu.addAction(grid_action)

        # 4. 大小
        size_menu = menu.addMenu("📏 猫猫大小")
        cur_scale = int(self.store.data.get("scale_percent", 100))
        for pct, label in ((75, "小巧 75%"), (100, "标准 100%"), (125, "大只 125%")):
            a = QAction(label, size_menu, checkable=True, checked=(cur_scale == pct))
            a.triggered.connect(lambda _=False, p=pct: self._set_scale(p))
            size_menu.addAction(a)

        menu.addSeparator()

        # 5. 召回 ＋ 双猫真动画交接（若存在第 2 只真动画猫）+ 导入第 2 只猫 + 打开制作器
        menu.addAction("📍 召回猫猫到桌面中间", self.recall_to_center)
        pets = self.assets.list_pets()
        if len(pets) >= 2:
            menu.addAction("🔄 双猫同屏交接班", lambda: self.trigger_real_handover())
        menu.addAction("➕ 导入第 2 只猫真动作包...", self._import_second_pet_dialog)
        menu.addAction("✨ 打开制作器（自建动作与声音）", self.launch_studio)

        menu.addSeparator()
        menu.addAction("👋 送小猫回家（退出）", self._quit_app)
        return menu

    def _trigger_named_action(self, action_id: str) -> None:
        self._cancel_handover()
        self._clear_motion()
        self._enforce_geometry_bounds()
        self._manual_action_until = time.monotonic() + 4.0
        if action_id == "28_03":
            # 仅当前猫真的具备 28_03 侧边爬墙动画时才爬墙，防止无爬墙动作的猫空滑上墙再掉落！
            if not self.assets.has_action(self.pet_name, "28_03"):
                self.play_action("24", state="fun", duration=2.4, flip_x=False, play_sound=True, max_sound_sec=2.2)
                return
            sr = self._screen_rect()
            self.move(sr.left() - self._pad_x_px - int(self._sprite_size_px * 0.12), self._floor_y())
            self.play_action("28_03", state="climb_left", duration=4.0, flip_x=False, play_sound=True)
        elif action_id in ("15_03", "17_04", "16"):
            go_right = self.x() < self._screen_rect().center().x()
            spd = 5.4 if action_id == "17_04" else (1.6 if action_id == "16" else 2.6)
            self.vx = spd if go_right else -spd
            st = "run" if action_id == "17_04" else ("stalk" if action_id == "16" else "walk")
            self.play_action(action_id, state=st, duration=4.0, flip_x=go_right, play_sound=True, max_sound_sec=3.5)
        else:
            self.play_action(action_id, state="fun", duration=4.0, flip_x=False, play_sound=True, max_sound_sec=3.8)
            if action_id == "21":
                self.typing_fx.spawn_demo_pulse()
                self.typing_fx.spawn_demo_pulse()

    def _toggle_sound(self, checked: bool) -> None:
        self.store.data["sound_enabled"] = checked
        if self._persist_config:
            self.store.save()
        if not checked:
            self.sound.stop()
            self._typing_sound_playing = False
        self._refresh_tray_menu()

    def _set_volume(self, level: str) -> None:
        self.store.data["volume_level"] = level
        if self._persist_config:
            self.store.save()
        self.sound.play_action(self.pet_name, "24", max_seconds=1.5, force=True)
        self._refresh_tray_menu()

    def _toggle_keyboard_sync(self, checked: bool) -> None:
        self.store.data["keyboard_sync"] = checked
        if self._persist_config:
            self.store.save()
        if not checked and self.state == "typing":
            self.sound.stop()
            self._typing_sound_playing = False
            self.play_action("08_02", state="idle", play_sound=False)
        self._refresh_tray_menu()

    def _toggle_mouse_sync(self, checked: bool) -> None:
        self.store.data["mouse_sync"] = checked
        if self._persist_config:
            self.store.save()
        if not checked and self.state == "mouse_use":
            self.play_action("08_02", state="idle", play_sound=False)
        self._refresh_tray_menu()

    def _trigger_mouse_demo(self) -> None:
        self._cancel_handover()
        self._clear_motion()
        self._enforce_geometry_bounds()
        self._manual_action_until = 0.0
        now = time.monotonic()
        self._last_mouse_active_at = now
        self._mouse_demo_until = now + 8.0
        self.play_action("01", state="mouse_use", duration=0.0, flip_x=False, play_sound=False, frame_ms=75)
        self.sound.play_mouse_click("left")

    def _toggle_roam(self, checked: bool) -> None:
        self.store.data["roam_enabled"] = checked
        if self._persist_config:
            self.store.save()
        if not checked and self.state in ("walk", "run", "stalk"):
            self._clear_motion()
            self.play_action("08_02", state="idle", play_sound=False)
        self._refresh_tray_menu()

    def _set_scale(self, pct: int) -> None:
        self.store.data["scale_percent"] = pct
        if self._persist_config:
            self.store.save()
        self._apply_size(initial=False)
        self._refresh_tray_menu()

    def _import_second_pet_dialog(self) -> None:
        choice = QMessageBox.question(
            self,
            "导入第 2 只猫真动作包",
            "选择导入方式：\n\n「是(Yes)」= 选择一个制作器生成的 ZIP 动作包\n「否(No)」= 选择一个包含 shime_*.png 的宠物文件夹",
            QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel,
        )
        if choice == QMessageBox.Cancel:
            return
        if choice == QMessageBox.Yes:
            path, _ = QFileDialog.getOpenFileName(self, "选择动作 ZIP 包", str(Path.home() / "Desktop"), "ZIP (*.zip)")
        else:
            path = QFileDialog.getExistingDirectory(self, "选择宠物动作文件夹", str(Path.home() / "Desktop"))
        if not path:
            return
        src = Path(path)
        name, ok = QInputDialog.getText(self, "给第 2 只猫起个名字", "宠物名字：", text=src.stem[:12])
        if not ok or not name.strip():
            return
        success, msg = import_second_real_pet(src, self.assets.img_root, name.strip())
        if success:
            self.assets.reload()
            self._refresh_tray_menu()
            QMessageBox.information(self, "导入成功", msg + "\n\n现在右键点「🔄 双猫同屏交接班」就能看它们同屏交接啦！")
        else:
            QMessageBox.warning(self, "导入失败", msg)

    def launch_studio(self) -> None:
        studio_exe = Path(REAL_PROJECT_DIR) / "MeoMeo桌宠.exe"
        studio_py = Path(REAL_PROJECT_DIR) / "MiaoMiaoStudio.py"
        creation = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        try:
            if studio_exe.is_file():
                subprocess.Popen(
                    [str(studio_exe)],
                    cwd=REAL_PROJECT_DIR,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    close_fds=True,
                )
            elif studio_py.is_file():
                subprocess.Popen(
                    [sys.executable, str(studio_py), "--studio"],
                    cwd=REAL_PROJECT_DIR,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    close_fds=True,
                    creationflags=creation,
                )
        except Exception as exc:
            QMessageBox.warning(self, "提示", f"无法打开动作制作器：{exc}")

    def _quit_app(self) -> None:
        self.sound.stop()
        self._cancel_handover()
        if self._persist_config:
            sx, sy = self._clamp_pos(self.x(), self.y())
            self.store.data["pos_x"] = sx
            self.store.data["pos_y"] = sy
            self.store.save()
        self.tray.hide()
        QApplication.quit()


# 兼容旧引用别名
MeoFunPetWindow = MeoMinimalPetWindow


def run_fun_pet(project_dir: str | None = None, smoke_test: bool = False) -> int:
    target_dir = project_dir or REAL_PROJECT_DIR
    log_dir = Path(target_dir) / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "玩趣桌宠运行日志.txt"
    if not smoke_test:
        try:
            # 写入真实运行进程 PID（穿透 .venv shim 外壳），方便重启/防双实例精准清理
            (Path(target_dir) / ".fun_pet.pid").write_text(str(os.getpid()), encoding="utf-8")
        except OSError:
            pass
    try:
        app = QApplication.instance() or QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(False)
        pet = MeoMinimalPetWindow(
            target_dir,
            persist_config=not smoke_test,
            muted_for_test=smoke_test,
        )
        pet.show()
        pet.raise_()
        _ensure_win32_topmost(pet)
        actions_cnt = len(pet.assets.list_actions(pet.pet_name))
        sounds_cnt = len(pet.assets._sound_index.get(pet.pet_name, {}))
        log_file.write_text(
            f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] MeoMeo 极简真猫桌宠启动成功 | "
            f"visible={pet.isVisible()} pos=({pet.x()},{pet.y()}) size=({pet.width()}x{pet.height()}) "
            f"pet={pet.pet_name} actions={actions_cnt} sounds={sounds_cnt} img_root={pet.assets.img_root}\n",
            encoding="utf-8",
        )
        if smoke_test:
            def _finish_smoke() -> None:
                check_pet = "MiaoMiao" if "MiaoMiao" in pet.assets.list_pets() else pet.pet_name
                ok = (
                    pet.isVisible()
                    and pet.y() <= pet._floor_y()
                    and len(pet.assets.get_frames(check_pet, "21", False)) == 30
                    and len(pet.assets.get_frames(check_pet, "28_03", False)) == 30
                    and pet.assets.get_sound_path(check_pet, "21") is not None
                    and pet.assets.get_sound_path(check_pet, "24") is not None
                )
                with open(log_file, "a", encoding="utf-8") as fp:
                    fp.write(f"SMOKE_TEST_OK={ok}\n")
                pet._quit_app()

            QTimer.singleShot(400, _finish_smoke)
        return app.exec_()
    except Exception:
        import traceback
        log_file.write_text(
            f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] 启动异常:\n{traceback.format_exc()}\n",
            encoding="utf-8",
        )
        return 1


if __name__ == "__main__":
    sys.exit(run_fun_pet(smoke_test="--smoke-test" in sys.argv))
