import os

# Must be set before the app/config singleton is imported.
os.environ["SPYFALL_ADMIN_KEY"] = "local-test-key"
os.environ["DISABLE_GAME_HISTORY_FILES"] = "true"
os.environ["SPYFALL_TEST_MODE"] = "false"
os.environ["ENTITIES_CONFIG_FILE"] = "normal/en.yaml"
