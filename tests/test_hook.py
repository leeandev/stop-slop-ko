# -*- coding: utf-8 -*-
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / "plugins" / "stop-slop-ko" / "hooks" / "stop-slop-doc-reminder.py"
sys.path.insert(0, str(HOOK.parent))
H = __import__("stop-slop-doc-reminder")


def home(installed=None, settings=None):
    d = Path(tempfile.mkdtemp())
    if installed is not None:
        (d / "plugins").mkdir()
        (d / "plugins" / "installed_plugins.json").write_text(installed, encoding="utf-8")
    if settings is not None:
        (d / "settings.json").write_text(settings, encoding="utf-8")
    return d


INSTALLED = json.dumps({"version": 2, "plugins": {"jasoseo@stop-slop-ko": [{"scope": "user"}]}})


class JasoseoActive(unittest.TestCase):
    def test_installed_enabled(self):
        self.assertTrue(H.jasoseo_active(home(INSTALLED, json.dumps({"enabledPlugins": {"jasoseo@stop-slop-ko": True}}))))

    def test_installed_no_settings(self):
        self.assertTrue(H.jasoseo_active(home(INSTALLED)))

    def test_disabled(self):
        self.assertFalse(H.jasoseo_active(home(INSTALLED, json.dumps({"enabledPlugins": {"jasoseo@stop-slop-ko": False}}))))

    def test_not_installed(self):
        self.assertFalse(H.jasoseo_active(home(json.dumps({"version": 2, "plugins": {}}))))

    def test_broken_settings_is_absent(self):
        self.assertFalse(H.jasoseo_active(home(INSTALLED, "{broken")))

    def test_missing_or_broken(self):
        self.assertFalse(H.jasoseo_active(home()))
        self.assertFalse(H.jasoseo_active(home("{broken")))


def project(settings=None, local=None):
    d = Path(tempfile.mkdtemp())
    (d / ".claude").mkdir()
    if settings is not None:
        (d / ".claude" / "settings.json").write_text(settings, encoding="utf-8")
    if local is not None:
        (d / ".claude" / "settings.local.json").write_text(local, encoding="utf-8")
    return d


def enabled(v):
    return json.dumps({"enabledPlugins": {"jasoseo@stop-slop-ko": v}})


def installed_in(path, scope="project"):
    return json.dumps({"version": 2, "plugins": {"jasoseo@stop-slop-ko": [
        {"scope": scope, "projectPath": str(path)}]}})


class JasoseoScope(unittest.TestCase):
    def test_project_install_inside_project(self):
        proj = project()
        self.assertTrue(H.jasoseo_active(home(installed_in(proj)), cwd=proj / "sub"))

    def test_project_install_other_cwd(self):
        proj, other = project(), project()
        self.assertFalse(H.jasoseo_active(home(installed_in(proj)), cwd=other))
        self.assertFalse(H.jasoseo_active(home(installed_in(proj, "local")), cwd=other))

    def test_project_settings_disable(self):
        proj = project(settings=enabled(False))
        self.assertFalse(H.jasoseo_active(home(INSTALLED), cwd=proj))

    def test_local_settings_beat_project_and_user(self):
        proj = project(settings=enabled(False), local=enabled(True))
        self.assertTrue(H.jasoseo_active(home(INSTALLED, enabled(False)), cwd=proj))

    def test_subfolder_reads_git_root_settings(self):
        proj = project(settings=enabled(False))
        (proj / ".git").mkdir()
        (proj / "sub" / "deep").mkdir(parents=True)
        self.assertFalse(H.jasoseo_active(home(INSTALLED), cwd=proj / "sub" / "deep"))

    def test_broken_project_settings_is_absent(self):
        proj = project(settings="{broken")
        self.assertFalse(H.jasoseo_active(home(INSTALLED), cwd=proj))


class Route(unittest.TestCase):
    def kind(self, prompt, jasoseo=True):
        r = H.route(prompt, jasoseo=jasoseo)
        return r[0] if r else None

    def test_prose(self):
        self.assertEqual(self.kind("리포트 초안 써줘"), "prose")
        self.assertEqual(self.kind("블로그 글 다듬어줘"), "prose")

    def test_dev_prompts_not_prose(self):
        for p in ["버그 리포트 작성해줘", "테스트 커버리지 리포트 생성해줘", "에러 리포트 정리해줘",
                  "이번 과제 코드 수정해줘", "과제 목록 정리해줘"]:
            self.assertIsNone(self.kind(p), p)

    def test_academic_task_prose(self):
        self.assertEqual(self.kind("수업 과제 글 써줘"), "prose")
        self.assertEqual(self.kind("과제물 다듬어줘"), "prose")

    def test_strong_prose_beats_formal_reference(self):
        self.assertEqual(self.kind("보고서를 참고해서 블로그 글 써줘"), "prose")
        self.assertEqual(self.kind("보고서를 문단 글로 다듬어줘"), "prose")

    def test_data_column_not_prose(self):
        self.assertIsNone(self.kind("이 CSV의 칼럼 이름 수정해줘"))
        self.assertEqual(self.kind("신문 칼럼 써줘"), "prose")

    def test_data_column_with_particle_not_prose(self):
        for p in ["칼럼을 추가해서 표 수정해줘", "DB 칼럼을 정리해줘"]:
            self.assertIsNone(self.kind(p, jasoseo=False), p)

    def test_work_reports_with_word_between_not_prose(self):
        for p in ["테스트 결과 리포트 작성해줘", "버그 분석 리포트 써줘", "장애 분석 리포트 초안 써줘",
                  "QA 리포트 정리해줘", "주간 리포트 작성해줘", "매출 분석 리포트 써줘"]:
            self.assertNotEqual(self.kind(p), "prose", p)
        self.assertEqual(self.kind("교양 수업 리포트 써줘"), "prose")

    def test_verb_ending_not_contribution(self):
        self.assertIsNone(self.kind("compact 하거나 handoff로 넘기고 새 세션에서 정리해야 하나"))
        self.assertEqual(self.kind("기고문 써줘"), "prose")
        self.assertEqual(self.kind("기고 글 다듬어줘"), "prose")
        self.assertEqual(self.kind("신문 기고를 작성해줘"), "prose")
        self.assertEqual(self.kind("잡지에 기고할 원고 다듬어줘"), "prose")
        self.assertEqual(self.kind("특별기고를 작성해줘"), "prose")
        self.assertIsNone(self.kind("경고 로그를 남기고 건너뛰게 수정해줘"))

    def test_task_notification_ignored(self):
        p = "<task-notification>\n<summary>내부 공유용 문서 정리 완료</summary>\n</task-notification>"
        self.assertIsNone(self.kind(p))
        self.assertIsNone(self.kind('<agent-message from="a1">\n[Subagent hand-back] 블로그 글 정리 완료\n</agent-message>'))
        self.assertEqual(self.kind("다음 결과를 보고서로 정리해줘:\n" + p), "slop")
        self.assertEqual(self.kind(p + "\n위 결과를 보고서로 정리해줘"), "slop")
        self.assertIsNone(self.kind('<agent-message from="a1">\n[Subagent hand-back] 블로그 글 정리 완료'))
        self.assertIsNone(self.kind("이거 뭐야?\n" + p))

    def test_pasted_content_ignored(self):
        paste = '<pasted_content id="5f7a">\n0:00 영상 자막. 보고서 초안 쓰는 법, 블로그 글 다듬기\n</pasted_content id="5f7a">'
        self.assertIsNone(self.kind(paste + "\n이거도 다른 영상인데 내용 요약하고 개선 사항 알려줘"))
        self.assertIsNone(self.kind(paste))
        self.assertIsNone(self.kind("<pasted_content>보고서 초안</pasted_content>\n뭐가 문제야?"))
        self.assertEqual(self.kind(paste + "\n위 자막으로 보고서 초안 써줘"), "slop")
        self.assertEqual(self.kind("다음 글을 블로그 글로 다듬어줘\n" + paste), "prose")
        # 닫는 태그가 없으면 붙여 넣은 글인지 확실하지 않으니 예전처럼 판정한다.
        self.assertEqual(self.kind('<pasted_content id="x">보고서 초안 써줘'), "slop")
        # 닫는 태그가 없는 블록이 뒤 블록의 닫는 태그와 짝지어져 사용자 말까지 지우면 안 된다.
        self.assertEqual(self.kind('<pasted_content id="a">내용\n보고서 초안 써줘\n<pasted_content id="b">메모</pasted_content id="b">'), "slop")
        # 붙여 넣은 글 안에 다른 id의 블록이 있어도 바깥 블록이 통째로 빠진다.
        nested = '<pasted_content id="y">앞 <pasted_content id="x">안</pasted_content id="x"> 보고서 초안 써줘</pasted_content id="y">'
        self.assertIsNone(self.kind(nested + "\n요약해줘"))
        self.assertIsNone(self.kind("<pasted_content>앞 <pasted_content>안</pasted_content> 보고서 초안 써줘</pasted_content>\n요약해줘"))
        # id가 다른 닫는 태그와는 짝짓지 않는다.
        self.assertEqual(self.kind('<pasted_content id="a">보고서 초안 써줘</pasted_content id="b">'), "slop")

    def test_non_dict_stdin_does_not_crash(self):
        for raw in [b"[1,2]", b'"x"']:
            r = subprocess.run([sys.executable, str(HOOK)], input=raw, capture_output=True)
            self.assertEqual(r.returncode, 0, raw)

    def test_gigo(self):
        self.assertEqual(self.kind("신문 기고 글 써줘"), "prose")
        self.assertEqual(self.kind("기고문 다듬어줘"), "prose")
        self.assertNotEqual(self.kind("기고만장한 상사한테 보낼 메일 써줘"), "prose")

    def test_report_stays_gaejo(self):
        self.assertEqual(self.kind("과제 보고서 써줘"), "slop")

    def test_jasoseo_two_states(self):
        self.assertIsNone(self.kind("자소서 초안 써줘", jasoseo=True))
        self.assertEqual(self.kind("자소서 초안 써줘", jasoseo=False), "prose")
        self.assertIsNone(self.kind("/jasoseo A사 2번", jasoseo=False))

    def test_selftest_passes(self):
        r = subprocess.run([sys.executable, str(HOOK), "--selftest"], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stdout.decode("utf-8", "replace"))


if __name__ == "__main__":
    unittest.main()
