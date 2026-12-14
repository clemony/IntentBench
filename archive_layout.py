"""The current archive layout and compatibility with frozen Astra path fields."""

from pathlib import Path


ROOT = Path(__file__).resolve().parent
OPENAI = ROOT / 'OpenAi'
API_SWEEP_EVIDENCE = OPENAI / 'api_sweep_evidence.json'
ASTRA = OPENAI / 'Astra'
PASS_DIRECTORIES = {
    'sol': (OPENAI / 'Sol', OPENAI / 'Sol/pass-2', OPENAI / 'Sol/pass-3'),
    **{family.lower(): tuple(OPENAI / family / f'{family.lower()}-pass-{n}' for n in (1, 2, 3))
       for family in ('Astra', 'Terra', 'Luna')},
}
ASTRA_STUDIES = tuple(ASTRA / name for name in ('astra-blind-audit', 'astra-challenge-replay', 'astra-neutral-repeat'))


def astra_path(reference):
    """Resolve root-relative paths preserved in the archived Astra JSON."""
    path = Path(reference)
    if path.parts[:1] == ('results',):
        return ASTRA.joinpath(*path.parts[1:])
    return ROOT / path


def astra_reference(path):
    """Keep the original path encoding in files with frozen checksums."""
    return (Path('results') / path.relative_to(ASTRA)).as_posix()
