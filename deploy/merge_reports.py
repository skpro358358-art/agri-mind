"""Merge the backtest reports saved by the last cloud run into the repository's reports/ folder.

For each crop (tag, e.g. real_onion) the copy with the newer backtest_stamp_<tag>.txt wins as a whole set (metrics,
champions, calibration, predictions, report, SARIMAX benchmark), so a backtest run locally and committed is not
overwritten by an older one saved on GitHub, and a newer weekly one on GitHub is not lost. Daily outputs (forecasts,
model cards) always come from the saved copy, which is the newer one.

  python deploy/merge_reports.py <saved_reports_dir> reports
"""
import re
import shutil
import sys
from pathlib import Path

SET = ("backtest_metrics_{t}.csv", "champions_{t}.csv", "reliability_{t}.json", "backtest_predictions_{t}.csv.gz",
       "backtest_{t}.md", "sarimax_benchmark_{t}.csv", "sarimax_benchmark_{t}.md", "accuracy_detail_{t}.json",
       "market_gate_{t}.json", "backtest_stamp_{t}.txt")


def stamp(d: Path, tag: str) -> str:
    p = d / f"backtest_stamp_{tag}.txt"
    return p.read_text().strip() if p.exists() else ""


def merge(saved: Path, repo: Path) -> list[str]:
    log = []
    tags = {m.group(1) for f in saved.glob("*") if (m := re.match(r"(?:backtest_metrics|champions)_(.+)\.csv$", f.name))}
    for tag in sorted(tags):
        new, old = stamp(saved, tag), stamp(repo, tag)
        if new > old:
            for pat in SET:
                f = saved / pat.format(t=tag)
                if f.exists():
                    shutil.copy2(f, repo / f.name)
            log.append(f"{tag}: saved copy is newer ({new or 'no stamp'} > {old or 'none'})")
        elif new and new == old:
            # same backtest, re-selected and committed (python -m app.ml.cli reselect): keep the repository's
            # selection, but fill in files it lacks, such as the backtest predictions, which are not committed
            filled = [pat.format(t=tag) for pat in SET if (saved / pat.format(t=tag)).exists()
                      and not (repo / pat.format(t=tag)).exists()]
            for name in filled:
                shutil.copy2(saved / name, repo / name)
            log.append(f"{tag}: keeping the repository copy ({old}); filled in {', '.join(filled) or 'nothing'}")
        else:
            log.append(f"{tag}: keeping the repository copy ({old})")
    for f in saved.glob("*"):
        if f.name.startswith(("forecasts_", "model_card_")):
            shutil.copy2(f, repo / f.name)
    return log


if __name__ == "__main__":
    print("\n".join(merge(Path(sys.argv[1]), Path(sys.argv[2]))))
