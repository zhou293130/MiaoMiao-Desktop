from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication

from action_library import ActionLibrary
import meo_fun_pet as mfp


class MinimalRealPetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._app = QApplication.instance() or QApplication([])

    def test_loads_full_30_frame_real_actions_and_normalized_wav_sounds(self):
        proj = str(Path(__file__).resolve().parents[1])
        store = mfp.PetConfigStore(proj)
        assets = mfp.RealPetAssetLoader(proj)
        sound = mfp.RealSoundEngine(assets, store)

        self.assertIn("MiaoMiao", assets.list_pets())
        # 验证核心动作直接加载完整 30 帧真实生成动画
        for aid in ("01", "15_03", "17_04", "21", "24", "26_02", "28_03", "07_02", "13", "10_02"):
            frames = assets.get_frames("MiaoMiao", aid, False)
            self.assertEqual(len(frames), 30, f"动作 {aid} 应加载完整 30 帧")
            self.assertFalse(frames[0].isNull())

        # 验证真实原声 WAV 可加载、写出纯 ASCII 缓存并真实异步播放成功（严防 SND_MEMORY 静音 Bug 复发！）
        for aid in ("21", "24", "07_02", "13", "28_03"):
            wav_path = assets.get_sound_path("MiaoMiao", aid)
            self.assertIsNotNone(wav_path, f"动作 {aid} 缺少原声 WAV")
            cached_file = sound._get_cached_wav_file(wav_path, 0.65, max_seconds=2.5)
            self.assertIsNotNone(cached_file)
            self.assertTrue(cached_file.is_file())
            self.assertTrue(cached_file.read_bytes().startswith(b"RIFF"))
        self.assertTrue(sound.play_action("MiaoMiao", "24", max_seconds=0.3, force=True))
        self.assertTrue(sound.play_mouse_click("left"))
        self.assertTrue(sound.play_mouse_click("right"))
        sound.stop()

    def test_minimal_pet_has_zero_office_bloat_and_supports_typing_rage_and_kick(self):
        proj = str(Path(__file__).resolve().parents[1])
        pet = mfp.MeoMinimalPetWindow(proj, persist_config=False, muted_for_test=True)
        pet.pet_name = "MiaoMiao"
        try:
            # 确认纯真猫窗口（无多余按钮栏、无弹窗盲盒，宽于画布预留左右音符飘浮透明气口）
            self.assertFalse(hasattr(pet, "dock"))
            self.assertGreater(pet.width(), pet._sprite_size_px)
            self.assertGreater(pet.height(), pet._sprite_size_px)

            # 模拟普通打字 -> 立刻切 21 快速敲键盘，并在键盘两侧生成音符/字母/符号粒子
            pet.key_poller.poll_pressed_vks = lambda: [0x41, 0x4B]  # 'A', 'K'
            pet._on_key_poll()
            self.assertEqual(pet.state, "typing")
            self.assertEqual(pet.action_id, "21")
            self.assertGreaterEqual(len(pet.typing_fx.particles), 2)
            # 确认左右两侧均生成飘浮粒子
            xs = [p.x for p in pet.typing_fx.particles]
            self.assertTrue(any(x < 100 for x in xs), f"键盘左侧应飘起符号: {xs}")
            self.assertTrue(any(x > 150 for x in xs), f"键盘右侧应飘起符号: {xs}")
            self.assertFalse(pet.grab().isNull())

            # 模拟高频猛敲 -> 触发打快急眼（24 喵叫抗议 或 26_02 赌气背对）
            pet._recent_key_times = [mfp.time.monotonic()] * 18
            pet._rage_cooldown_until = 0.0
            pet._on_key_poll()
            self.assertEqual(pet.state, "rage")
            self.assertIn(pet.action_id, ("24", "26_02"))

            # 模拟第 7 次空格 -> 触发 10_02 翘后腿弹贝斯神动作
            pet.state = "typing"
            pet.state_until = 0.0
            pet._recent_key_times.clear()
            pet._space_enter_count = 6
            pet.key_poller.poll_pressed_vks = lambda: [0x20]  # SPACE
            pet._on_key_poll()
            self.assertEqual(pet.state, "kick")
            self.assertEqual(pet.action_id, "10_02")

            # 模拟移动鼠标（左/中/右/上）并点击左键 -> 触发超萌大眼视线跟随 mouse_use
            pet.state = "idle"
            pet.state_until = 0.0
            pet.key_poller.poll_pressed_vks = lambda: []
            for nx, ny in ((0.15, 0.50), (0.50, 0.50), (0.85, 0.50), (0.50, 0.15)):
                pet.mouse_poller.poll = lambda _sr, x=nx, y=ny: (x, y, 28.0, True, False, True, False)
                pet._on_key_poll()
                self.assertEqual(pet.state, "mouse_use")
                self.assertFalse(pet.grab().isNull())
            # 验证 3 个零成本/实生成爆款互动（听歌摇头蹦迪 / 潜行飞扑抓鼠标 / 防偷窥捂脸不看）
            pet.trigger_music_dance(duration=4.0)
            self.assertEqual(pet.state, "music_dance")
            self.assertTrue(pet._music_uses_real_clip)
            self.assertEqual(pet.action_id, "headphones_dance")
            self.assertFalse(pet.grab().isNull())

            pet.trigger_stalk_cursor()
            self.assertEqual(pet.state, "stalk_cursor")
            self.assertEqual(pet.action_id, "16")
            self.assertFalse(pet.grab().isNull())

            pet.trigger_privacy_cover()
            self.assertEqual(pet.state, "privacy_cover")
            self.assertIn(pet.action_id, ("02", "11_02"))
            self.assertFalse(pet.grab().isNull())
            # 再次触发关闭捂脸
            pet.trigger_privacy_cover()
            self.assertEqual(pet.state, "idle")

            # 验证第 2 只真动画猫「奶牛小咪」已就绪，可触发真双猫同屏交接班
            self.assertIn("奶牛小咪", pet.assets.list_pets())
            self.assertEqual(len(pet.assets.get_frames("奶牛小咪", "17_04", False)), 30)
            self.assertEqual(len(pet.assets.get_frames("奶牛小咪", "24", False)), 30)
            self.assertEqual(len(pet.assets.get_frames("奶牛小咪", "01", False)), 30)
            self.assertIsNotNone(pet.assets.get_sound_path("奶牛小咪", "24"))
            pet.trigger_real_handover("奶牛小咪")
            self.assertEqual(pet.state, "handover")
            self.assertIsNotNone(pet._partner_win)
            pet._partner_win.close()
            pet._partner_win = None
        finally:
            pet.sound.stop()
            pet.tray.hide()
            pet.close()

    def test_config_store_persists_minimal_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = mfp.PetConfigStore(tmp)
            store.data["volume_level"] = "loud"
            store.data["scale_percent"] = 125
            store.data["roam_enabled"] = False
            store.save()

            reloaded = mfp.PetConfigStore(tmp)
            self.assertEqual(reloaded.data["volume_level"], "loud")
            self.assertEqual(reloaded.data["scale_percent"], 125)
            self.assertFalse(reloaded.data["roam_enabled"])

    def test_action_library_has_no_legacy_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = ActionLibrary(Path(tmp) / "action_library.json")
            for a in lib.list_actions():
                self.assertNotIn("老吴", a["name_zh"])

    def test_compact_menu_and_studio_custom_action_ui(self):
        proj = Path(__file__).resolve().parents[1]
        pet = mfp.MeoMinimalPetWindow(str(proj), persist_config=False, muted_for_test=True)
        pet.pet_name = "MiaoMiao"
        try:
            menu = pet._build_menu()
            self.assertIsNotNone(menu)
            # 主菜单紧凑且不撑屏
            self.assertLessEqual(menu.sizeHint().height(), 420)
            act_sub = next((a.menu() for a in menu.actions() if a.menu() and "演一个真动作" in a.text()), None)
            self.assertIsNotNone(act_sub)
            self.assertLessEqual(act_sub.sizeHint().height(), 460)
        finally:
            pet.sound.stop()
            pet.tray.hide()
            pet.close()

        html = (proj / "web_demo" / "index.html").read_text(encoding="utf-8")
        self.assertIn("action-picker-grid", html)
        self.assertIn("custom-action-box", html)
        self.assertIn("saveInlineCustomAction", html)
        self.assertIn("dashscope", html)

    def test_bounds_guardrail_dynamic_tray_climb_guard_and_handover_safety(self):
        proj = str(Path(__file__).resolve().parents[1])
        pet = mfp.MeoMinimalPetWindow(proj, persist_config=False, muted_for_test=True)
        try:
            sr = pet._screen_rect()
            floor_y = pet._floor_y()
            # 1. 强行塞进沉底越界坐标 (529, 973) ＋ 异 DPI 异常尺寸，每帧护栏必须立刻拉回可见地面！
            pet.resize(370, 285)
            pet.move(529, floor_y + 160)
            pet._on_physics_tick()
            self.assertEqual((pet.width(), pet.height()), (pet._win_w_px, pet._win_h_px))
            self.assertLessEqual(pet.y(), floor_y)

            # 2. 奶牛小咪不具备 28_03 侧边爬墙：触发 28_03 不应进入 climb_left/fall，且托盘菜单刷新后不出现爬墙项
            pet.pet_name = "奶牛小咪"
            pet._refresh_tray_menu()
            pet._trigger_named_action("28_03")
            self.assertNotIn(pet.state, ("climb_left", "climb_right", "fall"))
            self.assertLessEqual(pet.y(), floor_y)
            tray_menu = pet.tray.contextMenu()
            self.assertIsNotNone(tray_menu)
            self.assertTrue(any("召回" in a.text() for a in tray_menu.actions()))

            # 3. 交接班退场必须严格锁在主屏范围内（不跨过右边界闯入 125% 副屏），且结束后恢复满不透明度并刷新托盘菜单
            pet.pet_name = "MiaoMiao"
            pet.move(sr.right() - pet._win_w_px + pet._pad_x_px, floor_y)
            pet.trigger_real_handover("奶牛小咪")
            self.assertIsNotNone(pet._partner_win)
            max_seen_x = pet.x()
            for _ in range(220):
                if pet.state != "handover":
                    break
                pet._step_handover()
                max_seen_x = max(max_seen_x, pet.x())
            self.assertEqual(pet.pet_name, "奶牛小咪")
            self.assertIsNone(pet._partner_win)
            self.assertAlmostEqual(pet.windowOpacity(), 1.0, places=2)
            self.assertLessEqual(max_seen_x, sr.right() - pet._win_w_px + pet._pad_x_px)

            # 4. 召回按钮应打断交接、清理伴侣窗并把猫拉回主屏底部正中
            pet.trigger_real_handover("MiaoMiao")
            self.assertIsNotNone(pet._partner_win)
            pet.recall_to_center()
            self.assertIsNone(pet._partner_win)
            self.assertEqual(pet.y(), floor_y)
            self.assertAlmostEqual(pet.windowOpacity(), 1.0, places=2)

            # 5. 手动点出的「任务栏小跑 17_04 / 潜行摇摆 16」在表演期间不应被鼠标挪动秒抢断成 mouse_use
            pet.pet_name = "MiaoMiao"
            pet.key_poller.poll_pressed_vks = lambda: []
            pet.mouse_poller.poll = lambda _sr: (0.4, 0.4, 40.0, False, False, False, False)
            for aid, expect_state in (("17_04", "run"), ("16", "stalk"), ("15_03", "walk")):
                pet._trigger_named_action(aid)
                self.assertEqual(pet.state, expect_state)
                pet._on_key_poll()
                self.assertEqual(pet.state, expect_state, f"手动动作 {aid} 不应被鼠标同步秒打断")
        finally:
            pet.sound.stop()
            pet._cancel_handover()
            pet.tray.hide()
            pet.close()


if __name__ == "__main__":
    unittest.main()
