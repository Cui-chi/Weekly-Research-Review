import plistlib
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
LAUNCHD = ROOT / "wir" / "scheduler" / "launchd"


class LaunchdTests(unittest.TestCase):
    def _load(self, name):
        text = (LAUNCHD / name).read_text(encoding="utf-8")
        self.assertNotIn("/Users/", text)
        return plistlib.loads(text.encode("utf-8"))

    def test_daily_plist(self):
        data = self._load("com.wir.a-share.daily-refresh.plist")
        self.assertEqual(data["Label"], "com.wir.a-share.daily-refresh")
        self.assertEqual(data["StartCalendarInterval"]["Hour"], 17)
        self.assertEqual(data["StartCalendarInterval"]["Minute"], 30)
        self.assertIn("ProgramArguments", data)
        self.assertIn("WorkingDirectory", data)
        self.assertIn("RunAtLoad", data)

    def test_weekly_plist(self):
        data = self._load("com.wir.a-share.weekly-archive.plist")
        self.assertEqual(data["StartCalendarInterval"]["Weekday"], 6)
        self.assertEqual(data["StartCalendarInterval"]["Hour"], 9)
        self.assertEqual(data["StartCalendarInterval"]["Minute"], 30)

    def test_scripts_exist(self):
        for name in ("install.sh", "uninstall.sh", "status.sh"):
            text = (LAUNCHD / name).read_text(encoding="utf-8")
            self.assertIn("launchctl", text)

    def test_us_daily_plist(self):
        data = self._load("com.wir.us-equity.daily-refresh.plist")
        self.assertEqual(data["Label"], "com.wir.us-equity.daily-refresh")
        self.assertEqual(data["StartCalendarInterval"]["Hour"], 9)
        self.assertEqual(data["StartCalendarInterval"]["Minute"], 10)
        self.assertIn("US_EQUITY_DAILY_REFRESH", data["ProgramArguments"])
        self.assertEqual(data["EnvironmentVariables"]["TZ"], "Asia/Shanghai")
        self.assertFalse(data["RunAtLoad"])

    def test_us_weekly_plist(self):
        data = self._load("com.wir.us-equity.weekly-archive.plist")
        self.assertEqual(data["StartCalendarInterval"]["Weekday"], 6)
        self.assertEqual(data["StartCalendarInterval"]["Hour"], 9)
        self.assertEqual(data["StartCalendarInterval"]["Minute"], 20)
        self.assertIn("US_EQUITY_WEEKLY_ARCHIVE", data["ProgramArguments"])

    def test_no_time_overlaps_across_jobs(self):
        # 四个任务时间互不重叠，避免同一时刻触发多个launchd任务
        times = []
        for name in ("com.wir.a-share.daily-refresh.plist", "com.wir.a-share.weekly-archive.plist",
                     "com.wir.us-equity.daily-refresh.plist", "com.wir.us-equity.weekly-archive.plist"):
            data = self._load(name)
            interval = data["StartCalendarInterval"]
            times.append((interval.get("Weekday"), interval["Hour"], interval["Minute"]))
        self.assertEqual(len(times), len(set(times)))

    def test_scripts_cover_all_four_jobs(self):
        for name in ("install.sh", "uninstall.sh", "status.sh"):
            text = (LAUNCHD / name).read_text(encoding="utf-8")
            self.assertIn("com.wir.us-equity.daily-refresh", text)
            self.assertIn("com.wir.us-equity.weekly-archive", text)


if __name__ == "__main__":
    unittest.main()

