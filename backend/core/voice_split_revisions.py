"""Replace the active voices of one original while keeping the previous files."""
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp

from core.project_files import mark_split_source, pdf_filename, project_voice_lock
from core.voice_assignments import load_voice_record, voice_assignment_path
from core.voice_split import split_pdf_by_groups


def _previous_voices(project_path, source):
    sidecar_dir = voice_assignment_path(project_path, source).parent
    for sidecar in sorted(sidecar_dir.glob("*.json")):
        filename = sidecar.stem
        if not pdf_filename(filename) or filename == source:
            continue
        if load_voice_record(project_path, filename, source=source):
            yield filename


def replace_voice_split(project_path, source, groups):
    project = Path(project_path)
    with project_voice_lock(project, replacing=True), TemporaryDirectory(dir=project) as directory:
        staging = Path(directory)
        previous = list(_previous_voices(project, source))
        reserved = {path.name for path in project.iterdir()} - set(previous)
        created = split_pdf_by_groups(
            str(project / source), groups, directory, source, reserved_filenames=reserved,
        )
        if not created:
            return created

        archived = []
        published = []
        archive = None
        try:
            if previous:
                parent = project / ".previous-voice-splits" / source
                parent.mkdir(parents=True, exist_ok=True)
                archive = Path(mkdtemp(prefix="split-", dir=parent))
                voice_assignment_path(archive, source).parent.mkdir()
                for filename in previous:
                    for original in (project / filename, voice_assignment_path(project, filename)):
                        target = archive / original.relative_to(project)
                        original.rename(target)
                        archived.append((target, original))

            voice_assignment_path(project, source).parent.mkdir(exist_ok=True)
            for filename in created:
                for target in (project / filename, voice_assignment_path(project, filename)):
                    os.link(staging / target.relative_to(project), target)
                    published.append(target)
            mark_split_source(project, source)
        except OSError:
            for target in reversed(published):
                target.unlink()
            for moved, original in reversed(archived):
                moved.rename(original)
            if archive:
                shutil.rmtree(archive, ignore_errors=True)
            raise
        return created
