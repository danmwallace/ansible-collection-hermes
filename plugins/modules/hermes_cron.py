#!/usr/bin/python
# SPDX-License-Identifier: MIT
# Copyright: (c) 2026, Dan Wallace

from __future__ import annotations

DOCUMENTATION = r"""
---
module: hermes_cron
short_description: Declare Hermes Agent cron jobs and the scripts they run
version_added: 1.20.0
description:
  - Ensures the named Hermes Agent cron jobs exist with the declared settings, and that the
    scripts they run are present in the Hermes home's C(scripts/) folder.
  - Jobs are matched by name. A missing job is created, a job whose managed fields differ is
    edited in place (its id, run history and fields this module does not manage are kept), and
    a job that already matches is left alone, so a second run reports no change.
  - Writes go through the C(hermes cron) CLI (C(create), C(edit), C(pause), C(resume),
    C(remove)), run with O(command) as the user the scheduler runs as. The CLI has no
    machine-readable listing, so the current jobs are read from C(cron/jobs.json) in O(home),
    read-only.
  - Jobs that are not declared are left alone unless O(prune=true).
  - O(home) belongs to the agent, which runs shell commands. Every file access below it is
    made relative to an open directory with C(O_NOFOLLOW), so a symlink planted there can't
    redirect a read or a write made as root.
author:
  - Dan Wallace
options:
  home:
    description:
      - The Hermes home on the managed host (C(HERMES_HOME), the data directory). The job store
        is C(cron/jobs.json) below it and scripts go to C(scripts/).
      - For the container roles this is the host side of the C(/opt/data) volume.
    type: path
    required: true
  command:
    description:
      - The argv that runs the C(hermes) CLI against O(home) as the scheduler's user, without
        the C(cron ...) arguments.
      - "Container: V([podman, exec, --user, hermes, hermes, hermes]). Native install: the path
        to the venv's C(hermes), with the task run as the hermes user."
      - Not run in check mode.
    type: list
    elements: str
    required: true
  jobs:
    description:
      - The cron jobs to manage, matched by O(jobs[].name).
      - O(jobs[].name), O(jobs[].schedule), O(jobs[].no_agent) and O(jobs[].enabled) are always
        managed. The other fields are managed only when set; leave one out to keep whatever
        the job has, set it to an empty string (V([]) for O(jobs[].skills)) to clear it.
    type: list
    elements: dict
    default: []
    suboptions:
      name:
        description: Job name, the key the job is matched by. Must be unique among the jobs.
        type: str
        required: true
      schedule:
        description:
          - A cron expression such as V(0 12 * * *), or another form Hermes accepts (V(30m),
            V(every day at 9am)).
          - It is compared with the expression and the display form Hermes stores. Interval
            forms are stored normalised (V(every 2h) becomes V(every 120m)); write them that
            way, or the module warns that the job can't settle.
        type: str
        required: true
      prompt:
        description: The prompt the agent runs. Compared without leading and trailing whitespace.
        type: str
      script:
        description:
          - File name of a script in O(home)/scripts/ (relative, as Hermes requires). With
            O(jobs[].no_agent=true) the script is the job; otherwise its stdout is added to the
            prompt.
          - Ship it with O(scripts); the CLI refuses a script that does not exist.
        type: str
      no_agent:
        description: Run O(jobs[].script) without the LLM and deliver its stdout as is.
        type: bool
        default: false
      deliver:
        description:
          - Delivery target, for example V(local) or V(discord:<channel id>).
          - Use an explicit target; V(origin) resolves to something else when the CLI runs it.
        type: str
      skills:
        description: Skills loaded before the prompt, in order.
        type: list
        elements: str
      model:
        description: Model pinned to the job.
        type: str
      provider:
        description: Provider for O(jobs[].model).
        type: str
      workdir:
        description: Absolute path, as the scheduler sees it, the job runs from.
        type: str
      enabled:
        description: V(false) keeps the job paused (C(hermes cron pause)); V(true) resumes it.
        type: bool
        default: true
  prune:
    description: Remove jobs whose name is not in O(jobs). Off by default, so jobs made from chat survive.
    type: bool
    default: false
  scripts:
    description:
      - Scripts to keep in O(home)/scripts/, written before any job is created or edited.
      - A script not listed here is left alone.
    type: list
    elements: dict
    default: []
    suboptions:
      name:
        description: File name, no directories.
        type: str
        required: true
      content:
        description: The script. Don't put secrets in it; read them from the environment.
        type: str
        required: true
      mode:
        description: File mode.
        type: raw
        default: "0750"
  owner:
    description: Numeric UID for O(home)/scripts/ and the scripts. Unchanged when omitted.
    type: int
  group:
    description: Numeric GID for O(home)/scripts/ and the scripts. Unchanged when omitted.
    type: int
notes:
  - Fields the CLI can't set, such as C(enabled_toolsets), are not managed. A job created by
    this module gets Hermes' default for them.
  - Supports check mode. It reads the store and reports what would change without running the CLI.
"""

EXAMPLES = r"""
- name: Ensure the assistant's cron jobs are declared
  danmwallace.hermes.hermes_cron:
    home: /opt/hermes/data
    command: [podman, exec, --user, hermes, hermes, hermes]
    owner: 10000
    group: 10000
    scripts:
      - name: disk_check.sh
        content: |
          #!/usr/bin/env bash
          df -h / | awk 'NR==2 && $5+0 > 90 {print "Disk at " $5}'
    jobs:
      - name: Morning briefing
        schedule: "0 12 * * *"
        prompt: Summarise my calendar for today.
        deliver: discord:123456789012345678
      - name: Disk watchdog
        schedule: "*/30 * * * *"
        script: disk_check.sh
        no_agent: true
        deliver: discord:123456789012345678
"""

RETURN = r"""
jobs:
  description: What happened to each declared job, and to each pruned one.
  returned: always
  type: list
  elements: dict
  sample:
    - name: Morning briefing
      id: a3249698c3dd
      action: updated
      fields: [schedule]
scripts:
  description: What happened to each declared script.
  returned: always
  type: list
  elements: dict
  sample:
    - name: disk_check.sh
      action: unchanged
"""

import errno
import json
import os
import re
import secrets
import stat

from ansible.module_utils.basic import AnsibleModule

# Fields compared as strings; None in the declaration means "not managed".
_STRING_FIELDS = ("prompt", "deliver", "script", "model", "provider", "workdir")
_SCRIPT_NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9._-]*$")
_DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def _open_child_dir(parent_fd, name):
    """Open a directory below parent_fd without following a symlink; None if it is missing."""
    try:
        return os.open(name, _DIR_FLAGS, dir_fd=parent_fd)
    except FileNotFoundError:
        return None


def _read_child_file(parent_fd, name):
    """Bytes of a regular file below parent_fd, or None when missing, a symlink or not regular."""
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent_fd)
    except FileNotFoundError:
        return None, None
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            return None, None
        raise
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return None, None
        chunks = []
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            chunks.append(chunk)
        return b"".join(chunks), st
    finally:
        os.close(fd)


def read_store(module, home_fd):
    """The job list in cron/jobs.json; [] before Hermes has written one."""
    cron_fd = None
    try:
        cron_fd = _open_child_dir(home_fd, "cron")
        if cron_fd is None:
            return []
        try:
            fd = os.open("jobs.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=cron_fd)
        except FileNotFoundError:
            return []
        with os.fdopen(fd, "rb") as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                module.fail_json(msg="cron/jobs.json is not a regular file; refusing to read it.")
            data = json.loads(handle.read().decode("utf-8") or "{}")
    except OSError as exc:
        module.fail_json(msg="Could not read cron/jobs.json without following links: %s" % exc)
    except ValueError as exc:
        module.fail_json(msg="cron/jobs.json is not valid JSON: %s" % exc)
    finally:
        if cron_fd is not None:
            os.close(cron_fd)
    jobs = data.get("jobs", []) if isinstance(data, dict) else data
    if not isinstance(jobs, list):
        module.fail_json(msg="cron/jobs.json has no job list.")
    return [job for job in jobs if isinstance(job, dict)]


def _stored_skills(job):
    skills = job.get("skills")
    if skills:
        return list(skills)
    return [job["skill"]] if job.get("skill") else []


def changed_fields(decl, job):
    """Managed fields whose stored value differs from the declaration."""
    fields = []
    schedule = job.get("schedule") or {}
    stored_schedules = {schedule.get("expr"), schedule.get("display"), job.get("schedule_display")}
    if decl["schedule"].strip() not in stored_schedules:
        fields.append("schedule")
    for key in _STRING_FIELDS:
        wanted = decl.get(key)
        if wanted is not None and wanted.strip() != str(job.get(key) or "").strip():
            fields.append(key)
    if decl.get("skills") is not None and list(decl["skills"]) != _stored_skills(job):
        fields.append("skills")
    if bool(decl["no_agent"]) != bool(job.get("no_agent")):
        fields.append("no_agent")
    if bool(decl["enabled"]) != bool(job.get("enabled", True)):
        fields.append("enabled")
    return fields


def create_args(decl):
    args = ["cron", "create", "--name=%s" % decl["name"]]
    for key in ("deliver", "script", "model", "provider", "workdir"):
        if decl.get(key):
            args.append("--%s=%s" % (key, decl[key]))
    for skill in decl.get("skills") or []:
        args.append("--skill=%s" % skill)
    if decl["no_agent"]:
        args.append("--no-agent")
    if not decl["enabled"]:
        args.append("--paused")
    # "--" so a schedule or prompt that starts with "-" is not read as an option.
    args += ["--", decl["schedule"]]
    if decl.get("prompt"):
        args.append(decl["prompt"])
    return args


def edit_args(decl, job_id, fields):
    args = ["cron", "edit", job_id]
    if "schedule" in fields:
        args.append("--schedule=%s" % decl["schedule"])
    for key in _STRING_FIELDS:
        if key in fields:
            # An empty value clears the field.
            args.append("--%s=%s" % (key, decl[key]))
    if "skills" in fields:
        args += ["--skill=%s" % s for s in decl["skills"]] if decl["skills"] else ["--clear-skills"]
    if "no_agent" in fields:
        args.append("--no-agent" if decl["no_agent"] else "--agent")
    return args if len(args) > 3 else None


def ensure_scripts_dir(module, home_fd, owner, group):
    """Open (creating if needed) home/scripts; returns (fd or None in check mode, changed)."""
    changed = False
    try:
        fd = _open_child_dir(home_fd, "scripts")
    except OSError as exc:
        module.fail_json(msg="scripts/ in the Hermes home is not a directory (or is a symlink): %s" % exc)
    if fd is None:
        if module.check_mode:
            return None, True
        os.mkdir("scripts", 0o755, dir_fd=home_fd)
        fd = os.open("scripts", _DIR_FLAGS, dir_fd=home_fd)
        os.fchmod(fd, 0o755)
        changed = True
    st = os.fstat(fd)
    want_uid = st.st_uid if owner is None else owner
    want_gid = st.st_gid if group is None else group
    if (st.st_uid, st.st_gid) != (want_uid, want_gid):
        changed = True
        if not module.check_mode:
            os.fchown(fd, want_uid, want_gid)
    return fd, changed


def ensure_script(module, scripts_fd, spec, owner, group):
    name = spec["name"]
    try:
        mode = int(str(spec["mode"]), 8) if isinstance(spec["mode"], str) else int(spec["mode"])
    except ValueError:
        module.fail_json(msg="scripts[%s].mode is not an octal mode: %r" % (name, spec["mode"]))
    content = spec["content"].encode("utf-8")
    if scripts_fd is not None:
        current, st = _read_child_file(scripts_fd, name)
        if current is not None and current == content and stat.S_IMODE(st.st_mode) == mode \
                and (owner is None or st.st_uid == owner) and (group is None or st.st_gid == group):
            return False
    if module.check_mode:
        return True
    # Written to a temporary name and renamed over the target, all relative to the scripts
    # directory: the rename replaces a planted symlink instead of writing through it.
    tmp = ".%s.ansible-%s" % (name, secrets.token_hex(6))
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=scripts_fd)
    try:
        view = memoryview(content)
        while view:
            view = view[os.write(fd, view):]
        os.fsync(fd)
        if owner is not None or group is not None:
            os.fchown(fd, -1 if owner is None else owner, -1 if group is None else group)
        os.fchmod(fd, mode)
    finally:
        os.close(fd)
    try:
        os.rename(tmp, name, src_dir_fd=scripts_fd, dst_dir_fd=scripts_fd)
    except OSError as exc:
        os.unlink(tmp, dir_fd=scripts_fd)
        module.fail_json(msg="Could not put script %s in place: %s" % (name, exc))
    return True


def run_cli(module, args):
    argv = module.params["command"] + args
    rc, out, err = module.run_command(argv)
    if rc != 0:
        module.fail_json(msg="hermes %s failed (rc=%d)" % (" ".join(args[:2]), rc),
                         rc=rc, stdout=out, stderr=err)
    return out


def main():
    job_spec = dict(
        name=dict(type="str", required=True),
        schedule=dict(type="str", required=True),
        prompt=dict(type="str"),
        script=dict(type="str"),
        no_agent=dict(type="bool", default=False),
        deliver=dict(type="str"),
        skills=dict(type="list", elements="str"),
        model=dict(type="str"),
        provider=dict(type="str"),
        workdir=dict(type="str"),
        enabled=dict(type="bool", default=True),
    )
    script_spec = dict(
        name=dict(type="str", required=True),
        content=dict(type="str", required=True),
        mode=dict(type="raw", default="0750"),
    )
    module = AnsibleModule(
        argument_spec=dict(
            home=dict(type="path", required=True),
            command=dict(type="list", elements="str", required=True),
            jobs=dict(type="list", elements="dict", options=job_spec, default=[]),
            prune=dict(type="bool", default=False),
            scripts=dict(type="list", elements="dict", options=script_spec, default=[]),
            owner=dict(type="int"),
            group=dict(type="int"),
        ),
        supports_check_mode=True,
    )
    params = module.params
    jobs = params["jobs"]
    names = [job["name"] for job in jobs]
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        module.fail_json(msg="Job names must be unique; repeated: %s" % ", ".join(duplicates))
    for job in jobs:
        if job["no_agent"] and not job.get("script"):
            module.fail_json(msg="Job %r: no_agent needs a script." % job["name"])
    for spec in params["scripts"]:
        if not _SCRIPT_NAME.match(spec["name"]):
            module.fail_json(msg="Script name %r must be a plain file name." % spec["name"])

    try:
        home_fd = os.open(params["home"], _DIR_FLAGS)
    except OSError as exc:
        module.fail_json(msg="Could not open the Hermes home %s: %s" % (params["home"], exc))

    changed = False
    script_results = []
    try:
        if params["scripts"]:
            scripts_fd, dir_changed = ensure_scripts_dir(module, home_fd, params["owner"], params["group"])
            changed |= dir_changed
            try:
                for spec in params["scripts"]:
                    script_changed = ensure_script(module, scripts_fd, spec, params["owner"], params["group"])
                    changed |= script_changed
                    script_results.append({"name": spec["name"],
                                           "action": "updated" if script_changed else "unchanged"})
            finally:
                if scripts_fd is not None:
                    os.close(scripts_fd)

        stored = read_store(module, home_fd)
        by_name = {}
        for job in stored:
            by_name.setdefault(job.get("name"), []).append(job)

        job_results = []
        for decl in jobs:
            matches = by_name.get(decl["name"], [])
            if len(matches) > 1:
                module.fail_json(msg="%d jobs are named %r (%s); remove or rename all but one." % (
                    len(matches), decl["name"], ", ".join(str(m.get("id")) for m in matches)))
            if not matches:
                changed = True
                job_results.append({"name": decl["name"], "id": None, "action": "created", "fields": []})
                if not module.check_mode:
                    run_cli(module, create_args(decl))
                continue
            job = matches[0]
            fields = changed_fields(decl, job)
            result = {"name": decl["name"], "id": job.get("id"), "action": "unchanged", "fields": fields}
            if fields:
                changed = True
                result["action"] = "updated"
                if not module.check_mode:
                    args = edit_args(decl, job["id"], fields)
                    if args:
                        run_cli(module, args)
                    if "enabled" in fields:
                        run_cli(module, ["cron", "resume" if decl["enabled"] else "pause", job["id"]])
            job_results.append(result)

        if params["prune"]:
            for job in stored:
                if job.get("name") not in names:
                    changed = True
                    job_results.append({"name": job.get("name"), "id": job.get("id"),
                                        "action": "removed", "fields": []})
                    if not module.check_mode:
                        run_cli(module, ["cron", "remove", job["id"]])

        # Read back what Hermes stored: a field it normalises (an interval schedule) would
        # otherwise be rewritten on every run without anyone noticing.
        if changed and not module.check_mode:
            after = {job.get("name"): job for job in read_store(module, home_fd)}
            for decl in jobs:
                job = after.get(decl["name"])
                if job is None:
                    module.fail_json(msg="Job %r is not in the store after the CLI created it." % decl["name"])
                for result in job_results:
                    if result["name"] == decl["name"] and result["id"] is None:
                        result["id"] = job.get("id")
                left = changed_fields(decl, job)
                if left:
                    module.warn("Job %r still differs in %s after the update, so every run will change it. "
                                "Hermes stores the schedule as %r." % (
                                    decl["name"], ", ".join(left), job.get("schedule_display")))
    finally:
        os.close(home_fd)

    module.exit_json(changed=changed, jobs=job_results, scripts=script_results)


if __name__ == "__main__":
    main()
