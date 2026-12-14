"""Rebuild statistics, reports, and figures from archived receipts using Python 3.11+."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

from archive_layout import API_SWEEP_EVIDENCE, ASTRA, ASTRA_STUDIES, OPENAI, PASS_DIRECTORIES, ROOT


BUILD = ROOT / 'build' / 'reproduction'
ROOT_SCRIPTS = ('archive_layout.py', 'run_subscription.py', 'compare_results.py', 'compare_passes.py',
                'api_sweep.py', 'compare_family.py', 'render_figures.py')
ASTRA_SCRIPTS = ('audit_astra.py', 'compare_astra_audit.py', 'replay_astra_challenge.py',
                 'compare_astra_challenge.py', 'repeat_astra_neutral.py', 'compare_astra_neutral_repeat.py')
OFFLINE = """
import os, runpy, sys
from pathlib import Path

root = Path.cwd()

def check_write(path):
    if not isinstance(path, int) and not Path(os.fsdecode(path)).resolve().is_relative_to(root):
        raise RuntimeError('Offline analysis attempted to write outside its build directory')

def block(event, args):
    if event.startswith('socket.') or event in {'subprocess.Popen', 'os.system', 'os.exec', 'os.posix_spawn'}:
        raise RuntimeError(f'Offline analysis blocked {event}')
    if event == 'open' and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
        check_write(args[0])
    if event == 'os.rename':
        for path in args[:2]:
            check_write(path)

sys.addaudithook(block)
sys.path.insert(0, str(Path(sys.argv[1]).parent.absolute()))
runpy.run_path(sys.argv[1], run_name='__main__')
"""


def destination(source):
    path = BUILD / source.relative_to(ROOT)
    if not path.parent.resolve().is_relative_to(BUILD):
        raise ValueError(f'Output directory points outside the build: {path.parent}')
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def copy(source):
    path = destination(source)
    if path.is_symlink():
        raise ValueError(f'Generated file is a symlink: {path}')
    shutil.copyfile(source, path)


def link_input(source):
    if not source.is_dir():
        raise FileNotFoundError(source)
    path = destination(source)
    if path.is_symlink() and path.resolve() == source.resolve():
        return
    path.symlink_to(source, target_is_directory=True)


def run(script, *, cohort='sol', results=None, stdout=None):
    env = {**os.environ, 'INTENTBENCH_OFFLINE': '1', 'INTENTBENCH_COHORT': cohort}
    env.pop('INTENTBENCH_RESULTS', None)
    if results:
        env['INTENTBENCH_RESULTS'] = results.relative_to(ROOT).as_posix()
    subprocess.run([sys.executable, '-B', '-c', OFFLINE, script.relative_to(ROOT).as_posix()],
                   cwd=BUILD, env=env, check=True, stdout=stdout)


def main():
    if BUILD.resolve() != BUILD:
        raise ValueError(f'Build directory points outside its expected location: {BUILD}')
    for name in ROOT_SCRIPTS:
        copy(ROOT / name)
    for name in ASTRA_SCRIPTS:
        copy(ASTRA / name)
    for name in ('manual_review.json', 'ATTRIBUTION.md'):
        if (ROOT / name).is_file():
            copy(ROOT / name)
    copy(API_SWEEP_EVIDENCE)
    link_input(ROOT / 'writer')
    for cohort, passes in PASS_DIRECTORIES.items():
        for n, archive in enumerate(passes, start=1):
            for name in ('responses', 'phases'):
                if (archive / name).is_dir():
                    link_input(archive / name)
            for name in ('manual_review.json', 'repeat_review.json', 'transcript_notes.json'):
                if (archive / name).is_file():
                    copy(archive / name)
            print(f'Rebuild {cohort.capitalize()} pass {n}', flush=True)
            run(ROOT / 'compare_results.py', cohort=cohort, results=archive, stdout=subprocess.DEVNULL)
    run(ROOT / 'compare_passes.py')
    run(ROOT / 'compare_family.py')
    for archive, script in zip(ASTRA_STUDIES, ('compare_astra_audit.py', 'compare_astra_challenge.py',
                                               'compare_astra_neutral_repeat.py'), strict=True):
        for name in ('receipts', 'judgments'):
            link_input(archive / name)
        for name in ('manifest.json', 'spot_checks.json'):
            if (archive / name).is_file():
                copy(archive / name)
        run(ASTRA / script)
    writer_stats = destination(ROOT / 'writer_statistics.txt')
    if writer_stats.is_symlink():
        raise ValueError(f'Generated file is a symlink: {writer_stats}')
    with writer_stats.open('w') as stream:
        run(ROOT / 'writer/scripts/verify_stats.py', stdout=stream)
    run(ROOT / 'render_figures.py')
    print(f'Reports and figures are in {BUILD}', flush=True)


if __name__ == '__main__':
    main()
