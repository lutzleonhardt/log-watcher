"""Demo app — writes structured log lines and throws random exceptions."""

import argparse
import logging
import os
import random
import time
import traceback


class DatabaseConnectionError(Exception):
    """Simulated database connection failure."""


ERRORS = [
    (ZeroDivisionError, "Division by zero in calculate_metrics()"),
    (DatabaseConnectionError, "Connection to postgres:5432 refused after 3 retries"),
    (KeyError, "'user_id' not found in session payload"),
    (RuntimeError, "Worker thread exceeded max queue depth (5000)"),
]


def setup_logger(log_path: str) -> logging.Logger:
    os.makedirs(os.path.dirname(log_path) or ".", exist_ok=True)
    logger = logging.getLogger("demo_app")
    logger.setLevel(logging.DEBUG)
    handler = logging.FileHandler(log_path)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)-5s  %(message)s", datefmt="%Y-%m-%d %H:%M:%S"))
    logger.addHandler(handler)
    return logger


def run(log_path: str) -> None:
    logger = setup_logger(log_path)
    print(f"Demo app running — writing logs to {log_path}  (Ctrl+C to stop)")
    logger.info("Application started")

    cycle = 0
    while True:
        cycle += 1
        delay = random.uniform(5, 10)
        time.sleep(delay)

        # Normal heartbeat line
        logger.info(f"Heartbeat cycle={cycle}")

        # Throw a random exception
        error_cls, message = random.choice(ERRORS)
        try:
            raise error_cls(message)
        except Exception:
            tb = traceback.format_exc()
            logger.error(f"Unhandled exception: {message}\n{tb}")
            logger.info(f"Recovery — cycle {cycle} continues")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Demo app that generates log errors")
    parser.add_argument("--log", default="demo/app.log", help="Path to log file")
    args = parser.parse_args()
    try:
        run(args.log)
    except KeyboardInterrupt:
        print("\nDemo app stopped.")
