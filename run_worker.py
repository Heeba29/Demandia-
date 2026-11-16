"""Processus de fond DemandIA.

  python run_worker.py worker      -> consomme la file Redis (import des fichiers, recalculs)
  python run_worker.py scheduler   -> planifie le recalcul de chaque nuit (02:00 par défaut)
  python run_worker.py all         -> les deux dans un seul processus (pratique en développement)
  python run_worker.py now         -> recalcul immédiat de toutes les organisations, puis arrêt

Sans REDIS_URL, l'API exécute elle-même les tâches : seul « scheduler » et « now » ont alors un intérêt.
"""
import argparse
import logging
import threading

from src.demandia.config import get_settings
from src.demandia.db import init_db, make_engine
from src.demandia.queueing import RedisQueue
from src.demandia.tasks import TaskRunner
from src.demandia.worker import build_scheduler, enqueue_nightly, next_fire_time, run_worker

parser = argparse.ArgumentParser(description="Processus de fond DemandIA")
parser.add_argument("mode", choices=["worker", "scheduler", "all", "now"])
parser.add_argument("--hour", type=int, default=2)
parser.add_argument("--minute", type=int, default=0)
args = parser.parse_args()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
settings = get_settings()
settings.validate()
engine = make_engine(settings.database_url)
init_db(engine)
runner = TaskRunner(engine, settings, sync=(args.mode == "now" and not settings.redis_url))

if args.mode == "now":
    ids = enqueue_nightly(runner)
    print(f"{len(ids)} recalcul(s) {'en file' if isinstance(runner.queue, RedisQueue) else 'terminé(s)'}.")
elif args.mode == "worker":
    run_worker(runner)
else:
    scheduler = build_scheduler(runner, args.hour, args.minute)
    print(f"Prochain recalcul : {next_fire_time(args.hour, args.minute):%d/%m/%Y à %H:%M}")
    if args.mode == "all":
        threading.Thread(target=run_worker, args=(runner,), daemon=True).start()
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        print("Arrêt.")
