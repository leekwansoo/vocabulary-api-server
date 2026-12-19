import os
import unittest
from unittest.mock import patch

import launcher
from utils.app_paths import DATA_DIR_ENV


class FrozenLauncherTests(unittest.TestCase):
    def test_api_uses_executable_directory_for_data(self):
        with (
            patch.object(launcher.sys, "frozen", True, create=True),
            patch.dict(os.environ, {}, clear=True),
            patch.object(launcher.os, "chdir") as chdir,
            patch.object(launcher, "run_api") as run_api,
        ):
            launcher._run_api()
            chdir.assert_called_once_with(launcher.APP_ROOT)
            self.assertEqual(os.environ[DATA_DIR_ENV], str(launcher.APP_ROOT))
            run_api.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
