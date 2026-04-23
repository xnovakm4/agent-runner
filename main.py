import importlib
import pkgutil

import pytz
from apscheduler.schedulers.blocking import BlockingScheduler

import agents
from shared import config


def discover_agents(scheduler: BlockingScheduler) -> None:
    for _, module_name, _ in pkgutil.iter_modules(agents.__path__):
        module = importlib.import_module(f"agents.{module_name}")
        if hasattr(module, "register"):
            module.register(scheduler)
            print(f"[main] Registered agent: {module_name}")
        else:
            print(f"[main] Skipping {module_name}: no register() function")


def main() -> None:
    print(f"[main] Starting agent-runner (TZ={config.TZ}, DRY_RUN={config.DRY_RUN})")
    tz = pytz.timezone(config.TZ)
    scheduler = BlockingScheduler(timezone=tz)
    discover_agents(scheduler)
    print("[main] Scheduler starting — press Ctrl+C to stop")
    scheduler.start()


if __name__ == "__main__":
    main()
