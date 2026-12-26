from time import sleep

from universe.core.universe_clock import UniverseClock


def main() -> None:
    clock = UniverseClock()
    print("Universe | Real-time clock | Ctrl+C to exit")

    try:
        while True:
            sample = clock.sample()
            astronomical = sample.astronomical_time()
            print(
                f"UTC {sample.utc.isoformat(timespec='milliseconds')} | "
                f"TDB {astronomical.tdb.isot} | "
                f"dt {sample.elapsed_seconds:.3f} s | "
                f"session {sample.session_elapsed_seconds:.3f} s",
                flush=True,
            )
            sleep(1)
    except KeyboardInterrupt:
        print("\nClock display closed.")


if __name__ == "__main__":
    main()
