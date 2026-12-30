"""Run the SmartCentres REIT pipeline: acquire, prepare, load, analyze."""
import argparse

from src import acquire, analyze, config, load, prepare


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--refresh", action="store_true", help="download the raw data again (needs internet)")
    args = p.parse_args()
    if args.refresh or not (config.RAW / "manifest.json").exists():
        print("1. Acquire"); acquire.run()
    else:
        print("1. Acquire: using saved raw files (use --refresh to download again)")
    print("2. Prepare"); prepare.run()
    print("3. Load"); load.run(config.DEFAULT_DB)
    print("4. Analyze"); r = analyze.run(config.DEFAULT_DB)
    print(f"Done. {config.TARGET} ${r['price']:.2f}, yield {r['yield']:.2f}%, balanced rank {r['balanced_rank']} of {len(config.REITS)}")


if __name__ == "__main__":
    main()
