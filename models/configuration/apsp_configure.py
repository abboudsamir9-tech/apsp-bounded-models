from enum import Enum

class APSPConfigure():
    """Choose task and resource naming conventions."""

    class APSPConfig(Enum):
        SDF3 = 1,
        PAPER = 2,
        CUSTOM = 3

    def __init__(self):
        self.mode = APSPConfigure.APSPConfig.SDF3 # Set configuration mode
        self.custom_task_name = "tasks" # Set custom task name (if mode = CUSTOM)
        self.custom_resource_name = "resources" # Set custom task name (if mode = CUSTOM)



