#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# See scripts/TABULEX-LICENSE.txt.
#
# MIT License
#
# Copyright (c) 2026 juhyeonglee0409
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
"""Tabulex: check decision records and generate docs/decisions/CURRENT.md.

  python3 tabulex.py setup --lang ko     install or update a local project with observation. Preview with --dry-run
  python3 tabulex.py group connect DIR...   opt into one private handoff for selected projects
  python3 tabulex.py group status           inspect the optional shared connection
  python3 tabulex.py rollback             revert one managed upgrade and retain local observation data
  python3 scripts/tabulex.py doctor     show installation and review status without changing anything
  python3 scripts/tabulex.py trust      prepare or record the owner's choice of this session
  python3 tabulex.py init --lang en      set up a repository; needs the template folders next to this file
  python3 tabulex.py build               regenerate CURRENT.md, and keep decisions that are not in force in inactive/
  python3 tabulex.py check               check documents and, for a bound checkout, its local ledger
  python3 tabulex.py check --documents   check only shared documents, including a clone without its ledger
  python3 tabulex.py check --authority   require a binding and compare the local ledger with the documents
  python3 tabulex.py check --base main   also compare with main: rules added, dropped or rewritten since
  python3 tabulex.py backup --file FILE  save the local private ledger outside Git (plaintext)
  python3 tabulex.py restore --file FILE --dry-run   compare the backup to this checkout without writing
  python3 tabulex.py recovery-status      count matched and missing sources and show the restoration state
  python3 tabulex.py impact <ID>         list the decisions that rest on this one, to review them if it changes
  python3 tabulex.py init --extended     add studies and releases, also to a repository that is already set up
  python3 tabulex.py done <ID>           with the extended form: list what is still missing before this is finished

Run it from the root of your repository, or pass --root. It needs Git, Python 3.9+ and PyYAML.
Exit code: 1 if something is blocked, 0 if there are only warnings.
The rules are in RULES.md at https://github.com/juhyeonglee0409/tabulex
"""

from __future__ import annotations

import argparse
import os
import hashlib
import json
import tempfile
import re
import subprocess
import sys
import unicodedata
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.exit("tabulex: PyYAML is missing. Install it: python3 -m pip install PyYAML")

VERSION = "2.1.0"
HOME = "https://github.com/juhyeonglee0409/tabulex"
FOLDER = "docs/decisions"
INACTIVE = "docs/decisions/inactive"  # proposals and decisions that lost their force
EVIDENCE = "docs/evidence"  # raw output that a decision rests on, in one folder per decision
ID = re.compile(r"DL_[A-Z0-9_]+?_(\d{8})_\d{3}[A-Z]?(?![A-Za-z0-9])")
SHORT_ID = re.compile(r"(?<![A-Za-z0-9_])DL_\d+[A-Z]?(?![A-Za-z0-9_])")
SUPERSEDED = re.compile(r"superseded by ((?:DL|RS)_\w+(?:, (?:DL|RS)_\w+)*)")
STATUSES = ("proposed", "accepted", "rejected", "deprecated")
REQUIRED = ("id", "status", "date", "decision-makers", "area", "scope", "rule")
LISTS = ("rule", "supersedes", "depends-on", "migrated-from", "pending-updates")
OPTIONAL = ("recorded", "proposed-by", "review-when", "enforced-by") + LISTS[1:]
FROZEN = ("date", "decision-makers", "scope", "rule", "supersedes", "migrated-from")

# The extended form, on with 'extended: true' in config.yml: studies (RS) and releases (RL)
STUDIES = "docs/research"
RELEASES = "docs/releases"
ANY_ID = re.compile(ID.pattern.replace("DL_", "(?:DL|RS|RL)_", 1))
TOPIC = re.compile(r"(?:DL|RS|RL)_[A-Z0-9_]*[A-Z0-9]")
GOAL_FIELDS = ("needs-release", "done-when")  # extra fields for a decision
STUDY_FIELDS = ("id", "status", "date", "by", "holds-for")
STUDY_OPTIONAL = ("expect", "findings", "evidence", "depends-on", "supersedes", "done-when")
RELEASE_FIELDS = ("id", "status", "date", "by", "version", "where", "carries-out", "checks")
RELEASE_OPTIONAL = ("evidence",)
VERDICTS = ("supported", "failed", "unclear", "invalid", "not measured", "observed")
CHECKED = ("passed", "failed", "not run", "not recorded")
OPEN_CHECKS = CHECKED[2:]
LIVE = ("accepted", "proposed", "planned", "done", "released")

CONTEXT = "## Context and Problem Statement"
CARRY_OVER = "(?:carry-over|항목별 처리)"
# The words stand on the same line, or further down after ">" or a quotation mark.
QUOTE = re.compile(r"""(?:owner['’]s words|확정 원문)[^\n:]*:(?:[ \t]*|\s*(?=>|[-*_\d. ]*["'“‘「«]))(\S.*?)(?=\n\s*\n|\Z)""", re.I | re.S)
NO_QUOTE = re.compile(r"no quote on record|원문 없음", re.I)
COMMENT = re.compile(r"<!--.*?-->", re.S)  # a reader does not see it, so it proves nothing
PLACEHOLDER = re.compile(r"(?:tbd|todo|fixme|미정|작성 예정)(?:\s*[:(].*)?", re.I | re.S)
NOT_UTF8 = "not saved as UTF-8. Open it, check that the text is readable and save it as UTF-8"
DROPPED = re.compile(r"^## (?:Why it (?:was (?:dropped|rejected|stopped|rolled back)|is invalid)|(?:폐기|거절|중단|되돌린|무효) 이유)[ \t]*\n(.*?)(?=^## |\Z)", re.M | re.S)
RULED_OUT = re.compile(r"^## (?:Ruled out|안 쓴 방법)[ \t]*\n(.*?)(?=^## |\Z)", re.M | re.S)
NOT_RECORDS = ("CURRENT.md", "README.md", "EXTENDED.md")
SIGNPOSTS = ("AGENTS.md", "CLAUDE.md", "GEMINI.md")
PAGE_LIMIT = 4_000  # characters in the status page and in each generated page
STALE_DAYS = 7
STATE_DAYS = 30  # after this, ask the owner again whether the project is still running
STATES = {"진행 중": "active", "천천히": "slow", "중단": "stopped", "확인 필요": "not confirmed"}
STATE = re.compile(rf"^(?:State|상태): *({'|'.join((*STATES, *STATES.values()))})\b(?: *\(([^)\n]*)\))?", re.M)
OPEN_WORK = re.compile(r"^## (Now|Next|지금 하는 일|다음 (?:할 )?일)[ \t]*$", re.M)

TEXT = {
    "en": {
        "title": "Current rules", "entry": "Status and rules",
        "intro": ("This file is generated. Do not edit it. See [README.md](README.md) for how to change a rule.",
                  "The rules here, and the documents they point to, are in force now. "
                  "Open a decision file only to see the reason or to propose a change."),
        "area-intro": "In force together with the rules in [CURRENT.md](../CURRENT.md).",
        "others": ("Other areas", "Before you start, read the page of every area your task touches."),
        "scope": "Applies to", "source": "Source", "review": "Review when", "owner": "Owner", "settled": "Settled by",
        "enforced": "Checked by a tool, so not repeated here",
        "extended": ("# Studies and releases. See EXTENDED.md",
                     "To record a study or a release, or before you say that something is finished or live, follow `docs/decisions/EXTENDED.md`."),
        "state": ("'State: active (confirmed YYYY-MM-DD)', with slow or stopped in place of active if the owner says so. "
                  "If you cannot ask now, write 'State: not confirmed'"),
    },
    "ko": {
        "title": "현재 규칙", "entry": "현황과 규칙",
        "intro": ("자동 생성 파일이다. 직접 고치지 않는다. 고치는 방법은 [README.md](README.md)에 있다.",
                  "여기 있는 규칙과 여기서 가리키는 문서가 지금 유효하다. "
                  "이유가 필요하거나 규칙을 바꾸자고 할 때만 결정 파일을 연다."),
        "area-intro": "[CURRENT.md](../CURRENT.md)의 규칙과 함께 유효하다.",
        "others": ("다른 분야", "작업과 관련된 분야의 파일을 모두 읽고 시작한다."),
        "scope": "적용 범위", "source": "근거", "review": "다시 볼 때", "owner": "사용자", "settled": "정한 사람",
        "enforced": "도구가 검사하므로 여기에 풀어 적지 않는다",
        "extended": ("# 연구와 배포 기록. EXTENDED.md에 설명이 있다",
                     "연구나 배포를 기록할 때, 또는 무언가가 끝났거나 반영됐다고 말하기 전에 `docs/decisions/EXTENDED.md`를 따른다."),
        "state": ("'상태: 진행 중 (YYYY-MM-DD 확인)', with 천천히 or 중단 in place of 진행 중 if the owner says so. "
                  "If you cannot ask now, write '상태: 확인 필요'"),
    },
}


class Loader(yaml.BaseLoader):
    """Read every value as text (YAML would turn 18:00 into 1080) and reject duplicate keys."""

    def construct_mapping(self, node, deep=False):
        keys = [k.value for k, _ in node.value]
        for key in keys:
            if keys.count(key) > 1:
                raise yaml.YAMLError(f"duplicate field: {key}")
        return super().construct_mapping(node, deep)


@dataclass
class Decision:
    meta: dict
    body: str
    folder: str = FOLDER

    @property
    def id(self):
        return self.meta["id"]

    @property
    def status(self):
        return self.meta["status"]

    @property
    def successors(self):
        found = SUPERSEDED.fullmatch(self.status)
        return found[1].split(", ") if found else []

    @property
    def home(self):
        return FOLDER if self.status == "accepted" else INACTIVE

    @property
    def topic(self):
        return re.fullmatch(r"(?:DL|RS|RL)_(.+)_\d{8}_\d{3}[A-Z]?", self.id)[1]

    @property
    def title(self):
        return re.search(r"^# (\S.*)$", self.body, re.M)[1].strip()

    def get(self, name):
        return self.meta.get(name) or []


@dataclass
class Report:
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    notes: list = field(default_factory=list)


def read(path):
    """The text of a file, with or without a byte order mark. For any other encoding, see is_utf8."""
    return path.read_text(encoding="utf-8-sig", errors="replace")


def is_utf8(path):
    try:
        path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def load_config(root):
    path = root / FOLDER / "config.yml"
    if not path.exists():
        raise SystemExit(f"tabulex: {path} not found. Run from the repository root or pass --root.")
    if not is_utf8(path):
        raise SystemExit(f"tabulex: {path}: {NOT_UTF8}")
    try:
        config = yaml.load(read(path), Loader) or {}
    except yaml.YAMLError as error:
        raise SystemExit(f"tabulex: cannot read {path}: {error}")
    known = {"language": str, "owner": str, "status": str, "archive": str, "areas": list, "always-read": list,
             "guides": list, "history-sections": dict, "history": list, "extended": str, "trust-project": str,
             "initial-appointment": str}
    problems = [f"unknown setting: {x}" for x in config if x not in known]
    problems += [f"{k} must be a {t.__name__}" for k, t in known.items() if config.get(k) and not isinstance(config[k], t)]
    if "initial-appointment" in config and config["initial-appointment"] != "phrase":
        problems.append("initial-appointment must be phrase")
    if not config.get("areas"):
        problems.append("areas is required")
    if (config.get("extended") or "false") not in ("true", "false"):
        problems.append("extended must be true or false")
    if (config.get("language") or "en") not in TEXT:
        problems.append(f"language must be one of: {', '.join(TEXT)}")
    if not problems:
        problems += [f"always-read names an unknown area: {x}" for x in config.get("always-read") or [] if x not in config["areas"]]
        if len({area_file(x).lower() for x in config["areas"]}) < len(config["areas"]):
            problems.append("two areas have the same name")
    if problems:
        raise SystemExit(f"tabulex: {path}: " + "; ".join(problems))
    config["extended"] = config.get("extended") == "true"
    config["owner"] = config.get("owner") or TEXT[config.get("language") or "en"]["owner"]
    return config


def area_file(area):
    return "areas/" + re.sub(r"\W+", "-", unicodedata.normalize("NFC", area)).strip("-") + ".md"


def parse(text):
    """The fields and the body of a decision. Comments are left out of the body."""
    text = text.lstrip("\ufeff")
    if not text.startswith("---\n") or "\n---\n" not in text:
        raise ValueError("no front matter between --- lines at the top")
    head, body = text[4:].split("\n---\n", 1)
    meta = yaml.load(head, Loader)
    if not isinstance(meta, dict):
        raise ValueError("cannot read the front matter")
    return meta, COMMENT.sub("", body)


def is_date(value):
    try:
        return date.fromisoformat(value).isoformat() == value
    except (TypeError, ValueError):
        return False


def is_future(day):
    """True from the day after tomorrow, because it can be tomorrow for the owner and still today where this runs."""
    return date.fromisoformat(day) > date.today() + timedelta(days=1)


def field_errors(meta, body, stem, areas, owner, extended=False, reviewed=False):
    out = [f"missing field: {x}" for x in REQUIRED if not meta.get(x)]
    out += [f"unknown field: {x}" for x in meta if x not in REQUIRED + OPTIONAL + GOAL_FIELDS]
    if not extended:
        out += [f"{x} needs the extended form. Turn it on with init --extended" for x in GOAL_FIELDS if x in meta]
    for name, value in meta.items():
        if name in LISTS + ("done-when",):
            out += list_errors(name, value)
        elif not isinstance(value, str):
            out.append(f"{name} must be text")
    if out:
        return out
    out += goal_errors(meta)
    found = ID.fullmatch(meta["id"])
    if not found:
        out.append("id must look like DL_TOPIC_YYYYMMDD_001")
    elif found[1] != meta["date"].replace("-", ""):
        out.append(f"the date in the id is not the decision date {meta['date']}")
    if meta["id"] != stem:
        out.append(f"file name and id differ: {meta['id']}")
    if (meta["status"] not in STATUSES and not SUPERSEDED.fullmatch(meta["status"])
            and not (reviewed and meta["status"] == "suspended")):
        out.append(f"unknown status: {meta['status']}")
    bad_dates = [x for x in ("date", "recorded") if x in meta and not is_date(meta[x])]
    out += [f"{x} must be YYYY-MM-DD" for x in bad_dates]
    out += [f"{x} is in the future: {meta[x]}" for x in ("date", "recorded") if x in meta and x not in bad_dates and is_future(meta[x])]
    if not bad_dates and meta.get("recorded", meta["date"]) < meta["date"]:
        out.append("recorded is earlier than date")
    if meta["area"] not in areas:
        out.append(f"area is not in config.yml: {meta['area']}")
    if "migrated-from" in meta and "recorded" not in meta:
        out.append("a migrated decision needs recorded")
    if not re.search(r"^# \S", body, re.M):
        out.append("no title")
    context = re.search(rf"^{re.escape(CONTEXT)}\n(.*?)(?=^## |\Z)", body, re.M | re.S)
    if not context or is_blank(context[1]):
        out.append(f"no reason under '{CONTEXT}'")
    if meta["status"] in ("accepted", "rejected") and settled_by(meta, owner) and not quoted(body) and not NO_QUOTE.search(body):
        out.append("no line with the owner's words. Add \"Owner's words: ...\" or \"No quote on record\"")
    if meta["status"] == "deprecated" and not dropped_because(body):
        out.append("dropped without a reason. Add '## Why it was dropped'")
    if meta["status"] == "rejected" and not dropped_because(body):
        out.append("rejected without a reason. Add '## Why it was rejected'")
    for row in ruled_out(body):
        if len(row) < 3 or not all(filled_in(x) for x in row[:3]):
            out.append(f"ruled out without a reason: {row[0].strip()}. Say what it was, why not, and when that holds")
    if re.search(r"^##+ (Exceptions?|예외( ?(사항|조건))?)\s*$", body, re.M | re.I):
        out.append("exceptions belong in rule, not in the body")
    return out


def list_errors(name, value):
    if not isinstance(value, list) or not value or not all(isinstance(x, str) and x.strip() for x in value):
        return [f"{name} must be a non-empty list of text"]
    return [f"{name} lists the same value twice"] if len(set(value)) != len(value) else []


def goal_errors(meta):
    out = [] if meta.get("needs-release", "yes") == "yes" else ["needs-release can only be yes. Otherwise leave it out"]
    return out + [f"done-when names topics without a date, such as RL_ORDER_PAGE: {x}" for x in meta.get("done-when") or []
                  if not TOPIC.fullmatch(x) or ANY_ID.fullmatch(x)]


def settled_by(meta, owner):
    """True if the owner is one of the names, separated by commas, under decision-makers."""
    return owner.casefold() in (x.strip().casefold() for x in meta["decision-makers"].split(","))


def bare(text):
    return text.strip(" \t\n\"'“”‘’«»「」*_>.…?-")


def is_blank(text):
    """True for a text that says nothing, such as "..." or TBD."""
    return not bare(text) or bool(PLACEHOLDER.fullmatch(bare(text)))


def filled_in(text):
    """False for a blank or a placeholder such as <what the owner said>."""
    return not is_blank(text) and not bare(text).startswith(("<", "#"))


def quoted(body):
    return any(filled_in(NO_QUOTE.sub("", x)) for x in QUOTE.findall(body))


def dropped_because(body):
    found = DROPPED.search(body)
    return bool(found) and not is_blank(found[1])


def record_files(root):
    return [x for folder in (FOLDER, INACTIVE) for x in sorted((root / folder).glob("*.md")) if x.name not in NOT_RECORDS]


def load(root, report):
    config, decisions = load_config(root), {}
    for path in record_files(root):
        try:
            if not is_utf8(path):
                raise ValueError(NOT_UTF8)
            meta, body = parse(read(path))
            problems = field_errors(meta, body, path.stem, config["areas"], config["owner"], config["extended"],
                                    reviewed="trust-project" in config)
            if not problems and meta["id"] in decisions:
                problems = ["there are two files with this id"]
        except (ValueError, yaml.YAMLError) as error:
            problems = [str(error)]
        if problems:
            report.errors += [f"{path.name}: {x}" for x in problems]
        else:
            decisions[meta["id"]] = Decision(meta, body, path.parent.relative_to(root).as_posix())
    return config, decisions


def archived_ids(root, config, report):
    if not config.get("archive"):
        return []
    path = root / config["archive"]
    if not path.exists():
        report.errors.append(f"config.yml: archive not found: {config['archive']}")
        return []
    if not is_utf8(path):
        report.errors.append(f"{config['archive']}: {NOT_UTF8}")
    return re.findall(r"^## (DL_\w+)", read(path), re.M)


def plain(text):
    """Text without the differences in spacing and escaping between a rule and a table cell."""
    return " ".join(text.replace("\\|", "|").split()).rstrip(".").casefold()


def table_rows(section):
    """The cells of each row in a Markdown table, without the heading rows."""
    rows = [re.split(r"(?<!\\)\|", x.strip().strip("|")) for x in section.splitlines() if x.strip().startswith("|")]
    return rows[2:] if len(rows) > 1 and not "".join(rows[1]).strip(" :-") else rows


def ruled_out(body):
    return [row for section in RULED_OUT.findall(body) for row in table_rows(section)]


def without_later_notes(body):
    """The body of a decision without the sections that may be added after it was settled."""
    return RULED_OUT.sub("", DROPPED.sub("", body)).strip()


def carried(new, old):
    """The old rules that have a filled-in row in the new decision's '## <old ID> carry-over' table."""
    section = re.search(rf"^## {re.escape(old.id)} {CARRY_OVER}\s*\n(.*?)(?=^## |\Z)", new.body, re.M | re.S)
    return {plain(x[0]) for x in table_rows(section[1] if section else "") if len(x) > 1 and filled_in(x[1])}


def missing_paths(root, rules, planned_pages=None):
    """Files named in backticks, such as `docs/guide.md`, that do not exist in this repository."""
    for path in re.findall(r"`([^`\s]+/[^`\s]*\.\w+)`", "\n".join(rules)):
        elsewhere = path.startswith(("..", "~", "/")) or "://" in path or re.search(r"[*<>{}$]", path)
        if elsewhere:
            continue
        # During review, the next version of a guide may be created or removed by this very build.
        key = unicodedata.normalize("NFC", path)
        if planned_pages is not None and key in planned_pages:
            if not planned_pages[key]:
                yield path
        elif not (root / path).exists():
            yield path


def extra_files(root):
    return [x for folder, kind in ((STUDIES, "RS"), (RELEASES, "RL")) for x in sorted((root / folder).glob(f"{kind}_*.md"))]


def load_extra(root, config, report):
    """The studies and releases, as {id: record}. Empty without the extended form."""
    extra = {}
    for path in extra_files(root):
        if not config["extended"]:
            if ANY_ID.fullmatch(path.stem):
                report.errors.append(f"{path.name}: needs the extended form. Turn it on with init --extended")
            continue
        try:
            if not is_utf8(path):
                raise ValueError(NOT_UTF8)
            meta, body = parse(read(path))
            problems = (study_errors if path.stem.startswith("RS") else release_errors)(meta, body, path.stem)
        except (ValueError, yaml.YAMLError) as error:
            problems = [str(error)]
        if problems:
            report.errors += [f"{path.name}: {x}" for x in problems]
        else:
            extra[path.stem] = Decision(meta, body, path.parent.relative_to(root).as_posix())
    return extra


def extra_errors(meta, body, stem, required, optional, special):
    """What a study and a release have in common. The caller checks the fields under special."""
    out = [f"missing field: {x}" for x in required if not meta.get(x)]
    out += [f"unknown field: {x}" for x in meta if x not in required + optional]
    for name, value in meta.items():
        if name in ("expect", "evidence", "depends-on", "supersedes", "done-when", "carries-out"):
            out += list_errors(name, value)
        elif name not in special and not isinstance(value, str):
            out.append(f"{name} must be text")
    if out:
        return out
    found = ANY_ID.fullmatch(meta["id"])
    if not found or meta["id"] != stem:
        out.append(f"the file name and id must be the same and look like {stem[:2]}_TOPIC_YYYYMMDD_001")
    elif found[1] != meta["date"].replace("-", ""):
        out.append(f"the date in the id is not {meta['date']}")
    if not is_date(meta["date"]):
        out.append("date must be YYYY-MM-DD")
    elif is_future(meta["date"]):
        out.append(f"date is in the future: {meta['date']}")
    if not re.search(r"^# \S", body, re.M):
        out.append("no title")
    return out + goal_errors(meta)


def study_errors(meta, body, stem):
    out = extra_errors(meta, body, stem, STUDY_FIELDS, STUDY_OPTIONAL, ("findings",))
    if out:
        return out
    status, expect, findings = meta["status"], meta.get("expect") or [], meta.get("findings")
    if status not in ("planned", "done", "stopped", "invalid") and not SUPERSEDED.fullmatch(status):
        out.append(f"unknown status: {status}")
    if status == "stopped" and not dropped_because(body):
        out.append("stopped without a reason. Add '## Why it was stopped'")
    if status == "invalid" and not dropped_because(body):
        out.append("invalid without a reason. Add '## Why it is invalid'")
    if status == "planned":
        if not expect:
            out.append("a planned study says under expect what would count as an answer")
        if findings:
            out.append("a planned study has no findings yet. Set the status to done")
    if findings is not None and not (isinstance(findings, list) and findings and all(
            isinstance(x, dict) and len(x) == 1 and all(k in VERDICTS and isinstance(v, str) and filled_in(v) for k, v in x.items()) for x in findings)):
        return out + [f"each finding is a line such as '- observed: What came out'. It starts with one of: {', '.join(VERDICTS)}"]
    if status in ("done", "invalid") or SUPERSEDED.fullmatch(status):
        out += [f"a finished study needs {x}" for x in ("findings", "evidence") if not meta.get(x)]
        judged = [plain(v) for x in findings or [] for k, v in x.items() if k != "observed"]
        out += [f"no finding answers this line under expect. Copy it word for word: {x}" for x in expect if plain(x) not in judged]
        out += [f"more than one verdict for the same line under expect. Give it one: {x}" for x in expect if judged.count(plain(x)) > 1]
    for verdict, claim in ((k, v) for x in findings or [] for k, v in x.items()):
        if verdict in ("supported", "failed") and plain(claim) not in {plain(x) for x in expect}:
            out.append(f"'{verdict}' is only for a line under expect. Use observed for what you noticed along the way: {claim}")
    return out


def release_errors(meta, body, stem):
    out = extra_errors(meta, body, stem, RELEASE_FIELDS, RELEASE_OPTIONAL, ("checks",))
    checks = meta.get("checks")
    if checks and not (isinstance(checks, dict) and all(x in CHECKED for x in checks.values())):
        out.append(f"checks must name each check with one of: {', '.join(CHECKED)}")
    if not out and meta["status"] not in ("released", "rolled back"):
        out.append(f"unknown status: {meta['status']}")
    if not out and meta["status"] == "rolled back" and not dropped_because(body):
        out.append("rolled back without a reason. Add '## Why it was rolled back'")
    return out


def carried_out(extra):
    """The decisions that are in a release which was not rolled back."""
    return {x for r in extra.values() if r.status == "released" for x in r.get("carries-out")}


def check_extra(root, decisions, extra, report):
    err, warn, note = report.errors.append, report.warnings.append, report.notes.append
    studies = {k: x for k, x in extra.items() if k.startswith("RS")}
    for key, r in extra.items():
        for ref in r.get("depends-on"):
            if ref not in decisions and ref not in studies:
                err(f"{key}: depends-on names an unknown decision or study: {ref}")
        for ref in r.get("carries-out"):
            if ref not in decisions:
                err(f"{key}: carries-out names an unknown decision: {ref}")
            elif r.status == "released" and decisions[ref].status == "proposed":
                warn(f"{key}: released, but the owner has not settled {ref} yet")
        for ref in r.get("supersedes"):
            if ref not in studies:
                err(f"{key}: supersedes names an unknown study: {ref}")
            elif (r.status == "done" or r.successors) and key not in studies[ref].successors:
                err(f"{key}: the status of {ref} must be 'superseded by {key}'")
        for ref in r.successors:
            if ref not in studies or key not in studies[ref].get("supersedes"):
                err(f"{key}: superseded by {ref}, which does not list this study under supersedes")
            elif studies[ref].status == "planned":
                err(f"{key}: superseded by {ref}, which has no result yet. This study stands until it has one")
        for path in r.get("evidence"):
            if not re.search(r"\s|://", path) and not (root / path).exists():
                err(f"{key}: evidence that is not there: {path}")
    used = {x for d in (*decisions.values(), *extra.values()) if d.status in LIVE for x in d.get("depends-on")}
    unreleased = [d.id for d in decisions.values() if d.status == "accepted" and d.meta.get("needs-release") and d.id not in carried_out(extra)]
    unfinished = {x.id: missing_for(x, decisions, extra)[0] for x in (*decisions.values(), *extra.values())
                  if x.get("done-when") and x.status in ("accepted", "planned", "done")}
    for label, items in (("studies waiting for a result", [k for k, x in studies.items() if x.status == "planned"]),
                         ("studies that nothing rests on yet", [k for k, x in studies.items() if x.status == "done" and k not in used]),
                         ("decided, but in no release yet", unreleased),
                         ("not finished. See done <ID>", [k for k, x in unfinished.items() if x])):
        if items:
            note(f"{label}: {', '.join(items)}")
    note(f"{len(studies)} studies, {len(extra) - len(studies)} releases")


def releases_of(ids, extra):
    """The newest release of each topic that carries one of these decisions and was not rolled back."""
    topics = {}
    for r in extra.values():
        if r.status == "released" and ids & set(r.get("carries-out")):
            topics.setdefault(f"RL_{r.topic}", []).append(r)
    return {topic: newest(x) for topic, x in topics.items()}


def newest(records):
    return max(records, key=lambda x: (x.id.rsplit("_", 2)[1], x.id), default=None)


def missing_for(record, decisions, extra):
    """What is missing before this is finished, and what is worth knowing."""
    missing, notes, everything, seen = [], [], {**decisions, **extra}, set()

    def look(r):
        if r.id in seen:
            return
        seen.add(r.id)
        if r.id.startswith("DL"):
            if r.status != "accepted":
                missing.append(f"{r.id}: not in force ({r.status})")
            elif r.meta.get("needs-release"):
                if r.id not in carried_out(extra):
                    missing.append(f"{r.id}: in no release yet")
                for release in releases_of({r.id}, extra).values():
                    look(release)
        elif r.id.startswith("RS"):
            if r.status != "done":
                missing.append(f"{r.id}: " + ("no result yet" if r.status == "planned" else r.status))
            elif not any(d.status == "accepted" and r.id in d.get("depends-on") for d in decisions.values()):
                missing.append(f"{r.id}: no decision in force rests on it. Record what follows from it, also if nothing changes")
            notes.extend(f"{r.id}: {k}: {v}" for x in r.get("findings") for k, v in x.items() if k in ("unclear", "invalid", "not measured"))
        elif r.status != "released":
            missing.append(f"{r.id}: {r.status}")
        else:
            missing.extend(f"{r.id}: check failed: {k}" for k, v in r.meta["checks"].items() if v == "failed")
            notes.extend(f"{r.id}: check {v}: {k}" for k, v in r.meta["checks"].items() if v in OPEN_CHECKS)

    look(record)
    # Another release on the same topic says nothing about this goal. It has to carry the decision
    mine = {record.id} if record.id.startswith("DL") else {
        d.id for d in decisions.values() if d.status == "accepted" and record.id in d.get("depends-on")}
    for topic in record.get("done-when"):
        if topic.startswith("RL"):
            release = releases_of(mine, extra).get(topic)
            if release:
                look(release)
            else:
                exists = any(f"RL_{x.topic}" == topic for x in extra.values() if x.id.startswith("RL"))
                missing.append(f"{topic}: " + (f"no release that stands carries {' or '.join(sorted(mine)) or 'a decision that rests on this'}"
                                               if exists else "no record"))
            continue
        same = [x for x in everything.values() if f"{x.id[:2]}_{x.topic}" == topic]
        found = newest([x for x in same if x.status in ("accepted", "done")]) or newest(same)
        if not found:
            missing.append(f"{topic}: no record")
        else:
            look(found)
    return missing, notes


def done(root, key):
    report = Report()
    config, decisions = load(root, report)
    if not config["extended"]:
        raise SystemExit("tabulex: done needs the extended form. Turn it on with init --extended")
    extra = load_extra(root, config, report)
    record = decisions.get(key) or extra.get(key)
    if not record:
        raise SystemExit(f"tabulex: no record to read with this id: {key}")
    missing, notes = missing_for(record, decisions, extra)
    report.errors += missing
    report.notes += notes
    if not report.errors:
        report.notes.append(f"{record.title}: nothing is missing from what the records name")
    return report


def left_out(old, new, records):
    """What an earlier version or a replaced record named and none of the new ones does. A link may move on to a newer version."""
    have = {x for d in new for x in (*d.get("depends-on"), *d.get("supersedes"), d.id)}

    def kept(ref):
        d = records.get(ref)
        if ref in have or not d or not d.successors and d.status not in LIVE:
            return True  # also if what it rested on was dropped
        return any(kept(x) for x in d.successors)

    out = [f"depends-on {x}" for x in old.get("depends-on") or [] if not kept(x)]
    out += [f"done-when {x}" for x in old.get("done-when") or [] if not any(x in d.get("done-when") for d in new)]
    if old.get("needs-release") and not any(d.meta.get("needs-release") for d in new):
        out.append("needs-release")
    return out


def compare_links(old, record, records, report):
    """Warn about links and goals that disappeared since base, by an edit or because a new record did not take them over."""
    if record.status in LIVE:
        lost = left_out(old, [record], records)
        if lost:
            report.warnings.append(f"{record.id}: no longer names {', '.join(lost)}. Put it back unless that was on purpose, "
                                   "because impact and done go by it. Tell the owner if a goal got smaller")
    elif record.successors and not SUPERSEDED.fullmatch(str(old.get("status"))):
        news = [records[x] for x in record.successors if x in records]
        lost = left_out(record.meta, news, records) if news else []
        lost += [f"pending-updates '{x}'" for x in record.get("pending-updates") if news and not any(x in d.get("pending-updates") for d in news)]
        if news and record.meta.get("review-when") and not any(d.meta.get("review-when") for d in news):
            lost.append(f"review-when '{record.meta['review-when']}'")
        if lost:
            report.warnings.append(f"{', '.join(x.id for x in news)}: replaces {record.id} without {', '.join(lost)}. "
                                   "Add what still applies, and tell the owner if a goal got smaller")


def compare_extra(root, base, fork, decisions, extra, report):
    """Compare studies and releases with base: rewritten or deleted ones, new results and new releases."""
    err, warn, before = report.errors.append, report.warnings.append, {}

    def version(commit, name):
        try:
            return parse(git(root, "show", f"{commit}:./{name}").stdout)
        except (ValueError, yaml.YAMLError):
            return {}, ""

    for name in git(root, "ls-tree", "-r", "--name-only", fork, f"{STUDIES}/", f"{RELEASES}/").stdout.splitlines():
        key, (old, body) = Path(name).stem, version(fork, name)
        if not ANY_ID.fullmatch(key) or not old:
            continue
        before[key] = old.get("status")
        if key in extra:
            compare_links(old, extra[key], {**decisions, **extra}, report)
        if old.get("status") == "planned":
            continue
        if not (root / name).exists():
            err(f"{key}: a finished study or a release was deleted")
        elif key in extra:
            new = extra[key]
            fixed = ("date", "by", "holds-for", "expect", "findings", "supersedes", "version", "where", "carries-out")
            changed = [x for x in fixed if old.get(x) != new.meta.get(x)]
            changed += [f"check {k}" for k, v in (old.get("checks") or {}).items() if v not in OPEN_CHECKS and new.meta["checks"].get(k) != v]
            changed += [f"evidence {x}" for x in old.get("evidence") or [] if x not in new.get("evidence")]
            if changed:
                err(f"{key}: was rewritten ({', '.join(changed)}). Put it back and write a new one")
            if new.status == "planned" or old["status"] != new.status and (new.status == "released" or new.status in ("done", "stopped")):
                err(f"{key}: went from {old['status']} to {new.status}. Put it back and write a new one")
            if without_later_notes(body) != without_later_notes(new.body):
                warn(f"{key}: the body changed. Make sure it is only a correction")
    fresh = [x for k, x in extra.items() if x.status in ("done", "released") and before.get(k) not in ("done", "released")]
    for r in fresh:
        name = f"{r.folder}/{r.id}.md"
        if r.id.startswith("RS"):
            commits = [*git(root, "log", "--format=%H", f"{fork}..HEAD", "--", name).stdout.split(), fork]
            plans = [x for x, _ in (version(c, name) for c in commits) if x.get("status") == "planned"]  # newest first
            same = [x for x in plans if x.get("expect") == r.meta.get("expect")]
            if r.get("expect") and not same:
                warn(f"{r.id}: no earlier commit has this plan. If expect was written or changed after the result was known, "
                     "remove it and list the findings as observed")
            dropped = [x for x in (plans[0].get("expect") or [] if plans else []) if x not in r.get("expect")]
            if dropped:
                warn(f"{r.id}: the plan also expected this. Put it back and give it a verdict: {'; '.join(dropped)}")
            if plans and not any(x.get("holds-for") == r.meta["holds-for"] for x in same or plans):
                warn(f"{r.id}: holds-for is not what the plan said: {(same or plans)[0].get('holds-for')}. "
                     "Put the plan's words back, unless the test covered less. A wider claim needs a test of its own")
        failed = [k for k, v in (r.meta.get("checks") or {}).items() if v == "failed"]
        if failed:
            warn(f"{r.id}: released although a check failed: {', '.join(failed)}. Tell the owner")
    for label, kind in (("new results", "RS"), ("new releases", "RL")):
        items = [x.id for x in fresh if x.id.startswith(kind)]
        if items:
            report.notes.append(f"{label} since {base}: {', '.join(items)}")


def check_links(root, decisions, archive, report, extra, planned_pages=None):
    err, warn = report.errors.append, report.warnings.append
    for key, d in decisions.items():
        if key in archive:
            err(f"{key}: this id is already used in the archive")
        for name in ("supersedes", "depends-on"):
            for ref in d.get(name):
                if ref not in decisions and not (name == "depends-on" and ref in extra and ref.startswith("RS")):
                    err(f"{key}: {name} names an unknown decision: {ref}")
        for ref in d.get("migrated-from"):
            if ref not in archive:
                err(f"{key}: migrated-from names a decision that is not in the archive: {ref}")
        for ref in d.successors:
            new = decisions.get(ref)
            if not new:
                err(f"{key}: superseded by an unknown decision: {ref}")
            elif new.status in ("proposed", "rejected"):
                err(f"{key}: superseded by {ref}, which is not accepted. The old decision stays in force until it is")
            elif key not in new.get("supersedes"):
                err(f"{key}: {ref} does not list this decision under supersedes")
        if d.status in ("accepted", "suspended") or d.successors:
            for ref in d.get("supersedes"):
                if ref in decisions and key not in decisions[ref].successors:
                    err(f"{key}: the status of {ref} must be 'superseded by {key}'")
        news = [decisions[x] for x in d.successors if x in decisions]
        if news and len(d.get("rule")) > 1:
            kept = set().union(*(carried(x, d) for x in news))
            for rule in (x for x in d.get("rule") if plain(x) not in kept):
                err(f"{key}: copy this rule into a '## {key} carry-over' table in the new decision and say what happened to it: {rule}")
        if d.folder != d.home:
            err(f"{key}: {d.status.split()[0]} decisions belong in {d.home}/. Run build")
        if d.status == "accepted":
            for path in missing_paths(root, d.get("rule"), planned_pages):
                err(f"{key}: rule points to a missing file: {path}")
            if d.meta.get("enforced-by") and not (root / d.meta["enforced-by"]).is_file():
                err(f"{key}: enforced-by names a missing file: {d.meta['enforced-by']}")
            for ref in d.get("depends-on"):
                if ref in decisions and decisions[ref].status != "accepted":
                    warn(f"{key}: depends on {ref}, which is not in force. Review this decision")
                elif ref in extra and extra[ref].status != "done":
                    state = "has no result yet" if extra[ref].status == "planned" else f"is {extra[ref].status}"
                    warn(f"{key}: depends on {ref}, which {state}. Review this decision")
            for item in d.get("pending-updates"):
                warn(f"{key}: still to update: {item}")
            when = d.meta.get("review-when", "")
            if is_date(when) and when <= date.today().isoformat():
                warn(f"{key}: review date reached: {when}")
    for name in ("supersedes", "depends-on"):
        check_cycle(name, {**decisions, **extra}, report)
    topics = {}
    for d in (x for x in decisions.values() if x.status in ("accepted", "suspended")):
        topics.setdefault(d.topic, []).append(d.id)
    for ids in (x for x in topics.values() if len(x) > 1):
        err(f"{' and '.join(ids)} are in force for the same topic. Let one replace the other, or give the new one a topic of its own")


def check_evidence(root, decisions, report, extra):
    """Every folder in docs/evidence belongs to a decision that names it, and everything in it can be committed."""
    err, known = report.errors.append, {x.stem for x in (*record_files(root), *(extra_files(root) if extra else []))}
    texts = {k: "\n".join((x.body, *x.get("evidence"))) for k, x in {**decisions, **extra}.items()}
    for key, text in texts.items():
        for path in sorted(set(re.findall(rf"{EVIDENCE}/(?:DL|RS|RL)_\w+/[^\s`)|]*", text)) - set(extra[key].get("evidence") if key in extra else [])):
            if not (root / path.rstrip(".,")).exists():
                err(f"{key}: names evidence that is not there: {path}")
    for path in sorted((root / EVIDENCE).glob("[!.]*")):
        if path.is_file() and path.name != "README.md" or path.is_dir() and path.name not in known:
            err(f"{EVIDENCE}/{path.name}: evidence belongs in a folder named after its decision")
        elif path.name in texts and f"{EVIDENCE}/{path.name}/" not in texts[path.name]:
            err(f"{path.name}: say in the {'record' if path.name in extra else 'decision'} what {EVIDENCE}/{path.name}/ shows")
    ignored = git(root, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--", EVIDENCE).stdout
    for name in filter(None, ignored.split("\0")):
        if not Path(name).name.startswith("."):
            err(f"{name}: git ignores this file, so it would be lost. Rename it, for example to .txt")


def check_cycle(name, decisions, report):
    done, trail = set(), []

    def walk(key):
        if key in trail:
            report.errors.append(f"{name} forms a cycle: {' > '.join(trail[trail.index(key):] + [key])}")
            return
        if key in done or key not in decisions:
            return
        trail.append(key)
        for ref in decisions[key].get(name):
            walk(ref)
        trail.pop()
        done.add(key)

    for key in decisions:
        walk(key)


def rule_lines(text, history):
    """Yield (number, line), leaving out sections whose '#' or '##' heading starts with a history title."""
    skip = fenced = False
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        elif not fenced and re.match(r"##? ", line):
            skip = any(line.lstrip("# ").startswith(x) for x in history)
        if not skip:
            yield number, line


def check_guides(root, config, decisions, archive, report, extra):
    guides, history = list(config.get("guides") or []), config.get("history-sections") or {}
    if config.get("status") and config["status"] not in guides:
        guides.append(config["status"])
    for name in guides:
        path = root / name
        if not path.exists():
            report.errors.append(f"config.yml: file not found: {name}")
            continue
        if not is_utf8(path):
            report.errors.append(f"{name}: {NOT_UTF8}")
            continue
        text = read(path)
        for title in history.get(name, []):
            if not re.search(rf"^##? {re.escape(title)}", text, re.M):
                report.errors.append(f"config.yml: {name} has no history section '{title}'")
        for number, line in rule_lines(text, history.get(name, [])):
            for ref in (x[0] for x in ID.finditer(line)):
                where = f"{name}:{number}"
                if ref in archive:
                    report.errors.append(f"{where}: cites an archived decision: {ref}")
                elif ref not in decisions:
                    report.errors.append(f"{where}: cites an unknown decision: {ref}")
                elif decisions[ref].status == "proposed" and name == config.get("status"):
                    continue  # the status page may list what is waiting for the owner
                elif decisions[ref].status != "accepted":
                    report.errors.append(f"{where}: cites a decision that is not in force: {ref} ({decisions[ref].status})")
            for ref in (x[0] for x in ANY_ID.finditer(line) if config["extended"] and not x[0].startswith("DL")):
                if ref not in extra:
                    report.errors.append(f"{name}:{number}: cites an unknown study or release: {ref}")
                elif extra[ref].successors or extra[ref].status == "invalid":
                    report.errors.append(f"{name}:{number}: cites a study that no longer holds: {ref} ({extra[ref].status})")
            for ref in SHORT_ID.findall(line):
                report.errors.append(f"{name}:{number}: use the full id instead of {ref}")
    check_other_files(root, config, guides, decisions, archive, report)


def check_other_files(root, config, guides, decisions, archive, report):
    """Look through every file that git does not ignore for guides nobody listed, old decisions and broken links."""
    past = [x.rstrip("/") for x in config.get("history") or []]
    report.errors += [f"config.yml: history names a missing file or folder: {x}" for x in past if not (root / x).exists()]
    retired = {*archive, *(d.id for d in decisions.values() if d.status not in ("accepted", "proposed"))}
    found = git(root, "grep", "--no-index", "--exclude-standard", "-lIzE", "DL_[A-Z0-9_]+_[0-9]{8}_[0-9]{3}").stdout
    outdated = []
    for name in sorted(filter(None, found.split("\0"))):
        if any(name == x or name.startswith(f"{x}/") for x in (*past, EVIDENCE)):
            continue
        text = (root / name).read_text(encoding="utf-8", errors="replace")
        for link in re.findall(r"\]\((?![a-z]+:)([^)#\s]*DL_\w+\.md)", text) if name.endswith(".md") else []:
            if not (root / name).parent.joinpath(link).exists():
                report.errors.append(f"{name}: link to a decision that is not there: {link}")
        if name in guides or name == config.get("archive") or name.startswith((f"{FOLDER}/", "docs/archive/")):
            continue
        if name.startswith((f"{STUDIES}/RS_", f"{RELEASES}/RL_")):
            continue  # they say what was true on their day
        cited = {x[0] for x in ID.finditer(text)}
        signpost = Path(name).name in SIGNPOSTS or re.fullmatch(r"(docs/)?[^/]+\.md", name)
        if signpost and cited & decisions.keys():
            report.warnings.append(f"{name}: cites a decision but is not listed under guides in config.yml")
        if cited & retired:
            outdated.append(f"{name} ({', '.join(sorted(cited & retired))})")
    if outdated:
        more = f" and {len(outdated) - 10} more" if len(outdated) > 10 else ""
        report.warnings.append(f"decisions no longer in force are still cited in {', '.join(outdated[:10])}{more}. "
                               "Update them, or list files that only record the past under history in config.yml")


def git(root, *args):
    try:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        raise SystemExit("tabulex: git is not installed")


def check_status(root, config, report):
    """Warn when the status page has grown long or was left behind while work went on."""
    name = config.get("status")
    if not name or not (root / name).exists():
        return
    size = len(read(root / name))
    if size > PAGE_LIMIT:
        report.warnings.append(f"{name}: {size:,} characters, over {PAGE_LIMIT:,}. Take out finished work and move details to other documents")
    if git(root, "status", "--porcelain", "--", name).stdout.strip():
        return
    updated, latest = (git(root, "log", "-1", "--format=%ct", "--", x).stdout.strip() for x in (name, "."))
    days = (int(latest) - int(updated)) // 86400 if updated and latest else 0
    if days > STALE_DAYS:
        report.warnings.append(f"{name}: not updated for {days} days while other work was committed. Check that it is still true")


def check_state(root, config, decisions, report):
    """Block a status page that does not say whether the project is still running. Warn when it is time to ask again."""
    name = config.get("status")
    if not name or not (root / name).exists() or not is_utf8(root / name):
        return
    text = COMMENT.sub("", read(root / name))
    found = STATE.search(re.split(r"^## ", text, maxsplit=1, flags=re.M)[0])
    if not found:
        report.errors.append(f"{name}: does not say above the first ## heading whether the project is still running. "
                             f"Ask the owner and write {TEXT[config.get('language') or 'en']['state']}")
        return
    state, detail = STATES.get(found[1], found[1]), found[2] or ""
    if state == "not confirmed":
        report.warnings.append(f"{name}: the owner has not confirmed whether the project is still running. Ask before you recommend work")
        return
    day = re.search(r"\d{4}-\d\d-\d\d", detail)
    if not day or not is_date(day[0]):
        report.errors.append(f"{name}: the state needs the day on which the owner confirmed it, as YYYY-MM-DD in parentheses")
        return
    if is_future(day[0]):
        report.errors.append(f"{name}: the owner cannot have confirmed the state in the future: {day[0]}")
    if state == "stopped":
        if not any(x[0] in decisions and decisions[x[0]].status == "accepted" for x in ID.finditer(detail)):
            report.errors.append(f"{name}: the project is stopped, but no decision in force is named next to the date. Record who stopped it and why")
        for title in OPEN_WORK.findall(text):
            report.warnings.append(f"{name}: the project is stopped, but '## {title}' still lists work. Move what is open under a heading such as '## If it resumes'")
        return
    days = (date.today() - date.fromisoformat(day[0])).days
    if days > STATE_DAYS:
        report.warnings.append(f"{name}: the owner last confirmed the state of the project {days} days ago. Ask whether it still holds")


def compare_settled(root, fork, names, decisions, extra, report):
    """Compare every settled decision at fork with what it is now. Returns the statuses it had, and what moved or left the pages."""
    before, moved, hidden, files = {}, [], [], {x.name for x in record_files(root)}
    for name in names:
        path = Path(name)
        if path.suffix != ".md" or path.name in NOT_RECORDS or path.parent.as_posix() not in (FOLDER, INACTIVE):
            continue
        try:
            old, body = parse(git(root, "show", f"{fork}:./{name}").stdout)
        except (ValueError, yaml.YAMLError):
            continue
        before[path.stem] = old.get("status")
        if old.get("status") == "proposed":
            continue
        if path.name not in files:
            report.errors.append(f"{path.name}: a settled decision was deleted")
        elif path.stem in decisions:
            new = decisions[path.stem]
            compare_one(path.name, old, body, new, report)
            compare_links(old, new, {**decisions, **extra}, report)
            if old.get("status") == new.status == "accepted":
                if new.meta.get("enforced-by") and not old.get("enforced-by"):
                    hidden.append(new)
                if old.get("area") != new.meta["area"]:
                    moved.append(f"{path.stem} ({old.get('area')} > {new.meta['area']})")
    return before, moved, hidden


def compare_one(name, old, body, new, report):
    """Block a settled decision that was rewritten or whose status went back. Warn when its body changed."""
    changed, was = [x for x in FROZEN if old.get(x) != new.meta.get(x)], str(old.get("status"))
    if changed:
        report.errors.append(f"{name}: a settled decision was rewritten ({', '.join(changed)}). Supersede it instead")
    if new.status == "accepted" and (was in ("rejected", "deprecated") or SUPERSEDED.fullmatch(was)):
        report.errors.append(f"{name}: a decision that was {was} is in force again. Put it back and write a new decision")
    if new.status == "proposed":
        report.errors.append(f"{name}: a settled decision was turned back into a proposal")
    if was == "accepted" and new.status == "rejected":
        report.errors.append(f"{name}: an accepted decision cannot become rejected. Use deprecated and give the reason")
    lost = [x for x in ruled_out(body) if x not in ruled_out(new.body)]
    if lost or without_later_notes(body) != without_later_notes(new.body):
        report.warnings.append(f"{name}: the body of a settled decision changed. Make sure it is only a correction")


def compare_evidence(root, fork, report):
    raw = git(root, "diff", "-z", "--name-only", "--no-renames", "--relative", "--diff-filter=MDT", fork, "--", f"{EVIDENCE}/").stdout
    for name in filter(None, raw.split("\0")):
        report.errors.append(f"{name}: evidence was changed or deleted. Put it back, and add new results as a new file. "
                             "If it held a secret or personal data, leave it out and tell the owner")


def compare_new(new, decisions, config, report):
    """Check the decisions that came into force: same scope as another, and whether the owner settled them."""
    for d in new:
        same = [x.id for x in decisions.values() if x.status == "accepted" and plain(x.meta["scope"]) == plain(d.meta["scope"])
                and (x not in new or new.index(x) < new.index(d))]
        if same:
            report.warnings.append(f"{d.id}: applies to the same thing as {', '.join(same)}. Make sure they do not contradict each other")
        if d.id in config.get("_rulings", {}) or (config.get("_public_view") and projected_record(d, config)):
            continue
        if not settled_by(d.meta, config["owner"]):
            report.warnings.append(f"{d.id}: newly in force, settled by {d.meta['decision-makers']} and not by the owner. "
                                   "Tell the owner, and make sure it was within the scope given")
        elif quoted(d.body) or "migrated-from" in d.meta:
            continue
        elif d.meta.get("recorded", "") > d.meta["date"]:
            report.warnings.append(f"{d.id}: newly in force without the owner's own words. Ask the owner to confirm it")
        else:
            report.errors.append(f"{d.id}: a new decision needs the owner's own words. Copy them, or leave it proposed until the owner confirms it")


def compare(root, base, config, decisions, report, extra, exact=False):
    """Compare with the decisions at base: which are new, replaced, dropped, rewritten or deleted.

    A branch is compared with the point where it left base, so that later work on base does not count as a change.
    After a force push that point lies before the commits that were thrown away. exact compares with base itself."""
    fork = "" if exact else git(root, "merge-base", base, "HEAD").stdout.strip()
    fork = fork or base
    listing = git(root, "ls-tree", "-r", "--name-only", fork, f"{FOLDER}/")
    if listing.returncode:
        report.errors.append(f"cannot read the base commit: {base}. Nothing was compared, so a rewritten or deleted decision would not show")
        return
    if config.get("_documents") and VIEW in listing.stdout.splitlines() and not (root / VIEW).is_file():
        report.errors.append("TABULEX-REVIEW.json disappeared since the base. Check the document set")
    before, moved, hidden = compare_settled(root, fork, listing.stdout.splitlines(), decisions, extra, report)
    if config["extended"]:
        compare_extra(root, base, fork, decisions, extra, report)
    compare_evidence(root, fork, report)
    new = [d for d in decisions.values() if d.status == "accepted" and before.get(d.id) != "accepted"]
    gone = [d for d in decisions.values() if d.status != "accepted" and before.get(d.id) == "accepted"]
    for d in hidden + [x for x in new if x.meta.get("enforced-by")]:
        report.warnings.append(f"{d.id}: its rules are not on the rules pages because {d.meta['enforced-by']} checks them. "
                               "Make sure the check covers every one")
    compare_new(new, decisions, config, report)
    for d in gone:
        if d.status == "deprecated":
            report.warnings.append(f"{d.id}: dropped without a replacement. Make sure the owner decided this")
    turned_down = [d for d in decisions.values() if d.status == "rejected" and before.get(d.id) != "rejected"]
    for label, items in (("new in force", new), ("replaced", [d for d in gone if d.successors]), ("turned down", turned_down)):
        if items:
            if config.get("_documents") and label == "new in force":
                label = "newly marked accepted"
            report.notes.append(f"{label} since {base}: " + ", ".join(d.id for d in items))
    if moved:
        report.notes.append(f"moved to another area since {base}: " + ", ".join(moved))


def render_area(config, decisions, area, up=""):
    text, out = TEXT[config.get("language") or "en"], []
    rows = in_force(decisions, area)
    for d in (x for x in rows if not x.meta.get("enforced-by")):
        content, label = displayed_rules(d, config)
        out += [f"### {d.title}", "", f"{text['scope']}: {d.meta['scope']}", ""]
        out += [f"- {' '.join(x.split())}" for x in content]
        tail = f"{label or text['source']}: [{d.id}]({up}{d.id}.md)"
        if d.id in config.get("_rulings", {}):
            verdict = config["_rulings"][d.id]["verdict"]
            tail += "<br>" + describe(verdict, config) + source_note(config["_rulings"][d.id]["item"], config)
        elif d.id not in config.get("_inheritance", {}) and not settled_by(d.meta, config["owner"]):
            tail += f"<br>{text['settled']}: {d.meta['decision-makers']}"
        if d.meta.get("review-when"):
            tail += f"<br>{text['review']}: {d.meta['review-when']}"
        out += ["", tail + basis_footer(d, config), ""]
    checked = [f"- [{d.title}]({up}{d.id}.md): `{d.meta['enforced-by']}`" for d in rows if d.meta.get("enforced-by")]
    return out + ([f"{text['enforced']}:", "", *checked, ""] if checked else [])


def in_force(decisions, area):
    rows = [d for d in decisions.values() if d.meta["area"] == area and d.status == "accepted"]
    return sorted(rows, key=lambda x: (x.id.rsplit("_", 1)[1], x.id))


def render(config, decisions):
    """Return the generated pages as {path in docs/decisions: text}."""
    text = TEXT[config.get("language") or "en"]
    inherited = config.get("_inheritance", {})
    if inherited:
        decisions = {k: v for k, v in decisions.items()
                     if k not in inherited or any(r["state"] == "active" for r in inherited[k])}
    affected = {d.meta["area"] for k, d in decisions.items()
                if any(x["state"] == "active" and x["verdict"] == "inherited" for x in inherited.get(k, []))}
    used = [x for x in config["areas"] if in_force(decisions, x)]
    first = config.get("always-read") or config["areas"]
    main = [f"# {text['title']}", "", *(f"> {x}" for x in text["intro"]), ""]
    for area in (x for x in used if x in first):
        main += [f"## {area}", "", *render_area(config, decisions, area)]
    pages, others = {}, [x for x in used if x not in first]
    if others:
        main += [f"## {text['others'][0]}", "", text["others"][1], ""]
    for area in others:
        main.append(f"- [{area}]({area_file(area)}): " + " · ".join(d.title for d in in_force(decisions, area)))
        pages[area_file(area)] = [f"# {area}", "", f"> {text['intro'][0].replace('README.md)', '../README.md)')}",
                                  f"> {text['area-intro']}", "", *render_area(config, decisions, area, "../")]
    if affected:
        ko = config.get("language") == "ko"
        if affected.intersection(first):
            main[2:4] = basis_intro(ko, False, config)
        for area in affected.intersection(others):
            pages[area_file(area)][2:4] = basis_intro(ko, True, config)
    result = {name: "\n".join(lines).rstrip() + "\n" for name, lines in {"CURRENT.md": main, **pages}.items()}
    if config.get("_basis") and not config.get("_compact_basis"):
        long_pages = [key for key, value in result.items() if len(value) > PAGE_LIMIT]
        if long_pages:
            # Keep the actual rules. Only the historical labels can move to handoff.
            compact = render(dict(config, _compact_basis=True), decisions)
            for key in long_pages:
                result[key] = compact[key]
    return result


def leftovers(root, pages):
    """Generated area pages that no longer belong to an area."""
    generated = tuple(TEXT[x]["intro"][0].split(".")[0] for x in TEXT)
    for path in sorted((root / FOLDER / "areas").glob("*.md")):
        if unicodedata.normalize("NFC", f"areas/{path.name}") not in pages and any(x in read(path) for x in generated):
            yield path


def build(root):
    report = Report()
    root = root.resolve()
    config = load_config(root)
    if "trust-project" in config or private_folder(root).exists():
        try:
            import fcntl
            fd = os.open(root / FOLDER, os.O_RDONLY)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                config = load_config(root)
                b = book_for(root, config)
                require(b, "review state missing")
                report.notes.append("Review projection " + canonical(project(root, b, config)))
            finally:
                os.close(fd)
        except (ValueError, KeyError, TypeError, OSError, yaml.YAMLError) as exc:
            report.errors.append(str(exc))
        return report
    config, decisions = load(root, report)
    if not report.errors:
        pages = render(config, decisions)
        for path in leftovers(root, pages):
            path.unlink()
        for d in (x for x in decisions.values() if x.folder != x.home):
            (root / d.home).mkdir(exist_ok=True)
            (root / d.folder / f"{d.id}.md").rename(root / d.home / f"{d.id}.md")
            report.notes.append(f"{d.id}.md moved to {d.home}/")
        for name, text in pages.items():
            path = root / FOLDER / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(text, encoding="utf-8")
        report.notes.append(f"{', '.join(pages)} written from {len(decisions)} decisions")
    return report


def document_paths(root):
    """Do not follow a decision, guide or status file outside the shared checkout."""
    path_guard(root, root / FOLDER / "config.yml")
    try:
        config = load_config(root)
    except SystemExit:
        raise ValueError("invalid decision settings") from None
    if "trust-project" in config:
        require(EVENT_RX.fullmatch(config["trust-project"]), "invalid trust-project marker")
    for name in [INACTIVE, FOLDER + "/areas", FOLDER + "/CURRENT.md", VIEW, EVIDENCE,
                 config.get("status"), config.get("archive"), *(config.get("guides") or [])]:
        if name:
            path_guard(root, root / name)
    for path in [*record_files(root), *(root / FOLDER / "areas").glob("*.md")]:
        path_guard(root, path)
    if config.get("extended"):
        for name in (STUDIES, RELEASES):
            folder = path_guard(root, root / name)
            for path in folder.glob("*.md"):
                path_guard(root, path)


def document_view(config_hash, records, pages):
    """Consistency only. Hash public bytes and relative filenames, never a receipt or a log."""
    view = dict(format=1, config=config_hash, records=fingerprint(records), pages=fingerprint(checksums(pages)))
    return (canonical(view) + "\n").encode()


def shared_pages(root, config, report):
    """Read a projection without reconstructing private rulings or inferring hidden rules."""
    view = root / VIEW
    if not view.exists():
        return None  # Plain or just bound. Re-render the entire ordinary layout below.
    require("trust-project" in config and view.is_file(), "unexpected TABULEX-REVIEW.json without a binding")
    names = ["CURRENT.md"] + [area_file(x) for x in config["areas"]]
    files = {FOLDER + "/" + p: (root / FOLDER / p).read_bytes()
             for p in names if (root / FOLDER / p).is_file()}
    expected = document_view(disk_hash(root, FOLDER + "/config.yml"), record_map(root), files)
    if view.read_bytes() != expected or FOLDER + "/CURRENT.md" not in files:
        report.errors.append("TABULEX-REVIEW.json does not match the configuration, decisions or generated pages. "
                             "Check the complete set in the bound checkout")
    else:
        config["_public_view"] = True
    return {k[len(FOLDER)+1:]: raw.decode("utf-8") for k, raw in files.items()}


def projected_record(d, config):
    """Recognize only the exact public form when comparing new records with a Git base."""
    if len(d.get("rule")) != 1 or len(d.get("supersedes")) > 1:
        return False
    item = dict(id=d.id, area=d.meta["area"], scope=d.meta["scope"], title=d.title, rule=d.get("rule")[0])
    for vote in ("session", "operator"):
        for field in ("", "unavailable", "evidence"):
            row = dict(verdict=vote, item={**item, **({field: True} if field else {})})
            if d.get("supersedes"):
                row["previous"] = d.get("supersedes")[0]
            if project_item(row, config)[0] == d:
                return True
    return False


def check(root, base=None, exact=False, *, documents=False, authority=False):
    require(not (documents and authority), "select one check mode")
    report = Report()
    shared = None
    if documents:
        root = root.resolve(strict=True)
        document_paths(root)
        report.notes.append("DOCUMENTS ONLY. Authority NOT checked. Original events NOT checked.")
    config, decisions = load(root, report)
    if authority:
        require("trust-project" in config, "authority check requires a bound project")
    if documents:
        config["_documents"] = True
        shared = shared_pages(root, config, report)
    elif "trust-project" in config or private_folder(root.resolve()).exists():
        book = trusted_check(root.resolve(), config)
        report.notes.append("LOCAL LEDGER. Checked recorded history against local files. Original events NOT checked.")
        if book and read_only(book):
            report.notes.append("READ-ONLY RESTORE OR TRANSFER. No ruling authority is active here.")
    return document_report(root, config, decisions, report, base, exact, documents, shared)


def document_report(root, config, decisions, report, base=None, exact=False, documents=False, shared=None):
    archive = archived_ids(root, config, report)
    extra = load_extra(root, config, report)
    check_links(root, decisions, archive, report, extra)
    check_evidence(root, decisions, report, extra)
    check_guides(root, config, decisions, archive, report, extra)
    if config["extended"]:
        check_extra(root, decisions, extra, report)
    if not documents:
        research_advisory(root.resolve(), report)
    check_status(root, config, report)
    check_state(root, config, decisions, report)
    if base:
        compare(root, base, config, decisions, report, extra, exact)
    else:
        report.notes.append("not compared with an earlier commit. Add --base main to see rules added, dropped or rewritten")
    pages = render(config, decisions) if shared is None else shared
    for name, text in pages.items():
        path = root / FOLDER / name
        if shared is None and (not path.exists() or read(path) != text):
            advice = ("Check for a missing TABULEX-REVIEW.json or run build in the bound checkout"
                      if documents and "trust-project" in config else "Run build")
            report.errors.append(f"{name} does not match the decision files. {advice}")
        if len(text) > PAGE_LIMIT:
            advice = ("Set always-read in config.yml to split it by area" if not config.get("always-read") else
                      "Keep only what every task needs under always-read" if name == "CURRENT.md" else
                      "Split the area, or ask the owner which rules to merge or drop")
            report.warnings.append(f"{name}: {len(text):,} characters, over {PAGE_LIMIT:,}. {advice}")
    report.errors += [f"areas/{x.name} no longer belongs to an area. Run build" for x in leftovers(root, pages)]
    waiting = [d.id for d in decisions.values() if d.status == "proposed"]
    if waiting:
        report.notes.append("waiting for a decision: " + ", ".join(waiting))
    held = [d.id for d in decisions.values() if d.status == "suspended"]
    if held:
        report.notes.append("suspended: " + ", ".join(sorted(held)))
    active = [d for d in decisions.values() if d.status == "accepted"]
    unquoted = sum(not quoted(d.body) for d in active)
    if documents or "trust-project" in config:
        report.notes.append(f"{len(active)} documents marked accepted." +
                            (" Individual rules can be held separately." if "trust-project" in config else ""))
    else:
        report.notes.append(f"{len(active)} decisions in force, {unquoted} without the owner's own words")
    return report


def impact(root, key):
    """The records that rest on this one, as indented lines, and what else to look at."""
    report = Report()
    config, decisions = load(root, report)
    decisions = {**decisions, **load_extra(root, config, report)}
    if isinstance(key, str) and R_REF.fullmatch(key):
        return impact_research(root.resolve(), key, report, decisions)
    if key not in decisions:
        raise SystemExit(f"tabulex: no decision to read with this id: {key}")
    resting, below, queue = {}, {}, [key]
    for d in sorted(decisions.values(), key=lambda x: (x.status not in LIVE, x.id)):
        for ref in d.get("depends-on"):
            resting.setdefault(ref, []).append(d.id)

    def release_of(name):
        """The newest release that carries this decision, if both still stand."""
        found = newest([x for x in decisions.values() if x.status == "released" and name in x.get("carries-out")])
        return [found.id] if found and decisions[name].status == "accepted" else []

    def versions(name):
        """A decision and those it replaced. A link to an old version still counts."""
        found = [name]
        for x in found:
            found += [y for y in (decisions[x].get("supersedes") if x in decisions else []) if y not in found]
        return found

    seen = set(versions(key))
    for name in queue:
        for d in [*(d for x in versions(name) for d in resting.get(x, [])), *release_of(name)]:
            if d not in seen:
                seen.add(d)
                below.setdefault(name, []).append(d)
                queue.append(d)

    def lines(name, depth):
        under = [x for d in below.get(name, []) for x in lines(d, depth + 1)]
        d = decisions[name]
        if d.status not in LIVE and depth and not under:
            return []
        mark = "" if d.status in ("accepted", "done") else f", {d.status}" if d.status in (*LIVE, "stopped", "invalid") else ", not in force"
        return [(depth, d.status, f"{'  ' * depth}{d.title} ({name}{mark})"), *under]

    found = lines(key, 0)
    steps = [depth for depth, status, _ in found[1:] if status in LIVE]
    if steps:
        near = steps.count(1)
        report.notes.append(f"to review if it changes: {near} that rest on it directly, {len(steps) - near} through another")
    else:
        report.notes.append("no decision names it under depends-on. A link that nobody wrote down does not show here")
    for d in decisions.values():
        cited = {x[0] for x in ANY_ID.finditer(f"{d.meta} {d.body}")}
        if d.status in LIVE and d.status != "released" and key in cited and d.id not in seen and key not in d.get("supersedes"):
            report.notes.append(f"{d.id} mentions it but does not name it under depends-on. Add it there if it rests on it")
    past = (FOLDER, EVIDENCE, "docs/archive", config.get("archive") or FOLDER, *(x.rstrip("/") for x in config.get("history") or []))
    files = git(root, "grep", "--no-index", "--exclude-standard", "-lIzwF", key).stdout.split("\0")
    files = sorted(x for x in files if x and Path(x).stem not in decisions and not any(x == y or x.startswith(f"{y}/") for y in past))
    if files:
        report.notes.append(f"also cited in: {', '.join(files)}")
    if "trust-project" in config:
        b = book_for(root.resolve(), config)
        if key in b.get("inheritance", {}):
            report.notes.append("original record, current rule authority: " + ", ".join(
                f"#{n} {r['verdict']} ({r['state']})" for n, r in enumerate(b["inheritance"][key], 1)))
        if key in b["rows"]:
            tree = lineage(b, key)
            report.notes.append("reviewed versions: " + " -> ".join(
                x["id"] + " (" + x["state"] + ", " + x["origin"] + ")" for x in tree["members"]))
            report.notes.append("review events: " + " -> ".join(x["kind"] for x in tree["steps"]))
    return report, [text for _, _, text in found]


def extend(root):
    """Turn on the extended form in a repository that is set up. Stops before it writes anything if that is not possible."""
    config, source = load_config(root), Path(__file__).resolve().parent
    if "trust-project" in config or private_folder(root.resolve()).exists():
        raise SystemExit("tabulex: cannot extend a pinned configuration. Nothing was changed")
    language, guide, settings = config.get("language") or "en", root / FOLDER / "EXTENDED.md", root / FOLDER / "config.yml"
    text = source / "template-extended" / ("EXTENDED.ko.md" if language == "ko" else "EXTENDED.md")
    if config["extended"]:
        raise SystemExit("tabulex: the extended form is already on. Nothing was changed")
    if not text.exists():
        raise SystemExit(f"tabulex: init needs the template folders next to tabulex.py. Get them: git clone --depth 1 --branch v{VERSION} {HOME}")
    if guide.exists() or re.search(r"^extended *:", read(settings), re.M):
        raise SystemExit("tabulex: EXTENDED.md or the setting 'extended' is already there. Nothing was changed. Set 'extended: true' by hand")
    comment, line = TEXT[language]["extended"]
    guide.write_bytes(text.read_bytes())
    add_to(settings, f"{comment}\nextended: true\n")
    add_to(root / "AGENTS.md", f"{line}\n")
    report = Report(notes=["the extended form is on. Read docs/decisions/EXTENDED.md. There is nothing to record until a study or a release comes up"])
    copy = root / "scripts/tabulex.py"
    if not copy.exists() or f'\nVERSION = "{VERSION}"\n' not in read(copy):
        report.notes.append(f"next: replace this repository's copy of tabulex.py with version {VERSION}. An older one does not know the extended form")
    return report


def init(root, language, extended=False):
    """Set up a repository. Never overwrites a file: on a conflict it stops before it writes anything."""
    source, root = Path(__file__).resolve().parent, root.resolve()
    templates = [source / x for x in ("template", "template-ko")[:2 if language == "ko" else 1]]
    if not all(x.is_dir() for x in templates):
        raise SystemExit(f"tabulex: init needs the template folders next to tabulex.py. Get them: git clone --depth 1 --branch v{VERSION} {HOME}")
    top = git(root, "rev-parse", "--show-toplevel")
    if top.returncode:
        raise SystemExit(f"tabulex: {root} is not a Git repository. Run git init first")
    if Path(top.stdout.strip()).resolve() != root:
        raise SystemExit(f"tabulex: run init from the top folder of the repository: {top.stdout.strip()}")
    if root == source:
        raise SystemExit("tabulex: this is the copy of Tabulex itself. Run init from your own repository, or pass --root")
    if (root / FOLDER / "config.yml").exists():
        if extended:
            return extend(root)
        raise SystemExit("tabulex: Tabulex is already set up here. Nothing was changed")
    return populate(root, templates, language, extended)


def valid_notice(notice):
    """Require a regular copy of the terms supplied with this distribution."""
    if notice is None or notice.is_symlink() or not notice.is_file():
        return False
    text = notice.read_bytes()
    package_terms = Path(__file__).resolve().with_name("LICENSE")
    return bool(text.strip()) and (not package_terms.exists() or text == package_terms.read_bytes())


def populate(root, templates, language, extended):
    """Populate an empty project or the isolated setup preview."""
    files = {str(x.relative_to(folder).as_posix()): x for folder in templates for x in sorted(folder.rglob("*")) if x.is_file()}
    notice = files.get("scripts/TABULEX-LICENSE.txt")
    if not valid_notice(notice):
        raise SystemExit("tabulex: missing or inconsistent scripts/TABULEX-LICENSE.txt. Nothing was changed.")
    entry = {x: read(files.pop(x)) for x in ("AGENTS.md", "CLAUDE.md")}
    files["scripts/tabulex.py"] = Path(__file__).resolve()
    taken = [x for x in files if (root / x).exists() or (root / x).is_symlink()]
    if (root / FOLDER).exists() and not taken:
        taken = [FOLDER]
    if taken:
        raise SystemExit(f"tabulex: already there: {', '.join(taken)}. Nothing was changed. "
                         f"Move them or set up by hand. For an old decision log, see {HOME}/blob/main/RULES.md#moving-from-an-old-log")
    for name in entry:
        if (root / name).exists() and not is_utf8(root / name):
            raise SystemExit(f"tabulex: {name}: {NOT_UTF8}. Nothing was changed")
    for name, path in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(path.read_bytes())
    agents, claude = root / "AGENTS.md", root / "CLAUDE.md"
    if agents.exists():
        add_to(agents, f"## {TEXT[language]['entry']}\n\n{entry['AGENTS.md']}")
    else:
        agents.write_text(f"# {root.name}\n\n{entry['AGENTS.md']}", encoding="utf-8")
    present = read(claude).splitlines() if claude.exists() else []
    same = claude.exists() and claude.samefile(agents)  # one is a link to the other
    lines = [x for x in entry["CLAUDE.md"].splitlines() if x not in present and not (same and x == "@AGENTS.md")]
    if lines:
        add_to(claude, "\n".join(lines) + "\n")
    # Apply the default only when creating a project. Older settings and receipts are pinned.
    add_to(root / FOLDER / "config.yml", "initial-appointment: phrase\n")
    report = build(root)
    report.notes += [
        f"set up: {', '.join(sorted((*files, *entry)))}",
        "next: fill in docs/STATUS.md. Ask the owner whether the project is active, slow or stopped",
        "next: name the areas in docs/decisions/config.yml, and list the documents that state rules under guides",
        "next: record what the owner has already decided, as docs/decisions/README.md says. If there is nothing yet, record nothing",
        "next: run python3 scripts/tabulex.py build, then check, and commit everything together",
    ]
    if extended:
        report.notes += extend(root).notes
    return report


def add_to(path, text):
    """Append to a file and leave what is there as it is."""
    before = path.read_bytes() if path.exists() else b""
    gap = "" if not before else "\n" if before.endswith(b"\n") else "\n\n"
    path.write_bytes(before + (gap + text).encode("utf-8"))



# Optional private review mode. No remote transport, model call, or semantic gate.
# Content authority belongs to the designated session. We check event routing,
# the target revision and reproducibility of the resulting files.
VIEW = FOLDER + "/TABULEX-REVIEW.json"

# Message addresses and excerpts. These records are evidence, never a verdict.
# The scanner retains addresses only. Resolution reopens and pins every selected row.
FORM_TAG = "send_user_message_question_reply"
NON_HUMAN = ("# AGENTS.md", "<environment_context>", "<turn_aborted", "<realtime_delegation>",
             "<codex_delegation>", "<subagent_", "<system-reminder>", "<task-notification>", "<skill>")
SOURCE_TOOLS = ("locate", "resolve", "collect", "inspect")


# Local backups preserve the private decision history, not the checkout or full source logs.
# An archive is sensitive plaintext. Its checksum is for accidental damage, not authorship.
BACKUP_FORMAT = "tabulex-private-ledger-v1"
TRANSFER = ("backup", "restore", "recovery-status", "relink", "resume")
READ_ONLY = ("handoff", "lineage", "pending", "roles", "trail", "inheritance", "inspect",
             "resolve", "locate", "relay-search", "recovery-status", "relink", "resume")
READ_LINKS = ContextVar("tabulex_read_links", default={})


class TransferError(ValueError):
    """Messages are deliberately independent of paths, source text and rule names."""


def insist(ok, message):
    if not ok:
        raise TransferError(message)


def log_file(logical):
    # Only reads of historical evidence use this mapping. Never redirect a live voting session.
    return Path(READ_LINKS.get().get(str(logical), str(logical)))


def current_root(b):
    return b["moves"][-1]["root"] if b.get("moves") else b["root"]


def detached(b):
    return bool(b.get("moves") and b["moves"][-1]["at"] == len(b["history"]))


def read_only(b):
    return detached(b) or "departed" in b


def protected(path):
    info = path.lstat()
    insist(not path.is_symlink() and info.st_uid == os.geteuid() and info.st_mode & 0o077 == 0,
           "use an owner-only local file or private directory")


def install_private(path, raw):
    """Publish once by linking a fully written sibling. Never replace an existing file."""
    with tempfile.NamedTemporaryFile(dir=path.parent) as tmp:
        os.fchmod(tmp.fileno(), 0o600)
        tmp.write(raw)
        tmp.flush()
        os.fsync(tmp.fileno())
        os.link(tmp.name, path)
    sync_directory(path.parent)


def backup_path(root, path):
    target = path.parent.resolve(strict=True) / path.name
    insist(target.name and target.parent.is_dir() and not target.is_symlink(), "choose a regular backup file")
    insist(root not in target.parents and ".tabulex-private" not in target.parts
           and not any((p / ".git").exists() or p.name == ".git" for p in target.parents)
           and git(target.parent, "rev-parse", "--git-dir").returncode != 0,
           "keep private backups outside the checkout, Git and live ledger directories")
    return target


def verified_projection(root, b, config):
    check_projection(root, b)
    files, pages = project_files(root, b, config)
    require(checksums(files) == b["applied"], "reviewed records and decision files differ")
    require(checksums(pages) == projected_pages(root, b), "reviewed pages differ from their history")
    require((root / VIEW).exists() == (VIEW in pages), "unexpected document index")


def validate_snapshot(root, b):
    """Verify documents, replay, queues and caches locally. No transcript access or repair."""
    insist(b.get("format") == 1 and not b.get("pending") and "transaction" not in b,
           "need a completed ledger. Finish an interrupted write in its original checkout first")
    document_paths(root)
    report = Report()
    config, decisions = load(root, report)
    insist(config.get("trust-project") == b["project"] and not report.errors,
           "destination is not the same bound project or has invalid records")
    check_history(b, config)
    verified_projection(root, b, config)
    document_report(root, config, decisions, report)
    insist(not report.errors, "the shared documents failed validation")
    for token, item in b["drafts"].items():
        require(fingerprint([b["project"], item]) == token, "draft mismatch")
        packet_refs(b, [item])
    for token, packet in b.get("evidence", {}).items():
        require(evidence_id(packet) == token, "evidence mismatch")
    for tag in ("plans", "role_plans", "basis_plans"):
        for key, obj in b.get(tag, {}).items():
            plan = obj if tag == "basis_plans" else obj["plan"]
            require(plan["project"] == b["project"] and fingerprint(plan) == key, "plan mismatch")
    for key, batch in b["batches"].items():
        require(key == fingerprint([b["project"], batch["generation"], batch["queue"]])
                and all(b["drafts"][rev]["id"] == k for k, rev in batch["queue"].items()), "batch mismatch")
    return len(report.warnings)


def prefix_hash(path, size):
    h = hashlib.sha256()
    with path.open("rb") as src:
        while size:
            chunk = src.read(min(size, 1024 * 1024))
            require(chunk, "truncated source")
            h.update(chunk)
            size -= len(chunk)
    return h.hexdigest()


def live_pin(b):
    e = b["epochs"][-1]
    if not source_ready(e):
        return None
    path = Path(e["source"])
    size = path.stat().st_size
    return dict(bytes=size, sha256=prefix_hash(path, size))


def counts(b):
    return dict(events=len(b["history"]), generation=len(b["epochs"]), decisions=len(b["rows"]),
                inherited_rules=sum(map(len, b.get("inheritance", {}).values())),
                queued=len(b["queue"]), evidence_packets=len(b.get("evidence", {})))


def export_ledger(root, b, args):
    insist(not read_only(b), "use the original backup until this restored checkout resumes")
    folder = private_folder(root)
    protected(folder)
    protected(folder / "book.json")
    target = backup_path(root, args.file)
    insist(not target.exists(), "backup target already exists. Choose another name")
    warnings = validate_snapshot(root, b)
    pin = live_pin(b)
    body = dict(format=BACKUP_FORMAT, book=b, pin=pin)
    raw = (canonical(dict(payload=body, checksum=fingerprint(body))) + "\n").encode()
    # Recheck the saved head and the published files after reading the source.
    require(book_for(root, load_config(root)) == b, "ledger changed during backup")
    check_projection(root, b)
    install_private(target, raw)
    return dict(counts(b), sha256=digest(raw), bytes=len(raw), private_plaintext=True,
                transcript_files=0, current_prefix_saved=pin is not None, warnings=warnings)


def restore_ledger(root, args):
    target = backup_path(root, args.file)
    insist(target.is_file(), "missing local backup")
    protected(target)
    raw = target.read_bytes()
    checksum = digest(raw)
    insist(args.sha256 is None or args.sha256 == checksum, "backup does not match the supplied SHA-256")
    archive = unique_json(raw)
    fields(archive, ("payload", "checksum"))
    body = archive["payload"]
    fields(body, ("format", "book", "pin"))
    insist(body["format"] == BACKUP_FORMAT and fingerprint(body) == archive["checksum"],
           "wrong backup format or inconsistent backup contents")
    b = body["book"]
    insist(not read_only(b), "backup lacks a completed source placement")
    insist(not any((p / ".git").exists() for p in root.parents)
           and git(root.parent, "rev-parse", "--git-dir").returncode != 0,
           "the private ledger would be inside a parent Git repository")
    folder = path_guard(root.parent, private_folder(root))
    dest = path_guard(root.parent, folder / "book.json")
    if folder.exists():
        protected(folder)
    insist(not dest.exists(), "destination already has a ledger. Restore to a fresh checkout")
    warnings = validate_snapshot(root, b)
    mark = dict(at=len(b["history"]), root=str(root), ticket=os.urandom(16).hex(),
                archive=checksum, pin=body["pin"], previous=fingerprint(b))
    b.setdefault("moves", []).append(mark)
    check_history(b, load_config(root))
    result = dict(counts(b), sha256=checksum, pinned=args.sha256 is not None, warnings=warnings,
                  documents_match=True, source_events_checked=False, dry_run=args.dry_run, writable=False)
    if not args.dry_run:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        protected(folder)
        check_projection(root, b)
        insist(disk_hash(root, FOLDER + "/config.yml") == b["config"], "checkout changed during restore")
        install_private(dest, (canonical(dict(book=b, checksum=fingerprint(b))) + "\n").encode())
        result["ticket"] = mark["ticket"]
    return result


def source_catalog(b):
    """Group immutable logical addresses, including private role material and unvoted evidence."""
    entries = {}

    def group(log):
        info = entries.setdefault(log["path"], dict(log=log, calls=[], packets=[], refs=[]))
        require(info["log"] == log, "conflicting source identity")
        return info

    def visit(value):
        if isinstance(value, dict):
            if "log" in value and "address" in value:
                group(value["log"])["refs"].append(value)
            else:
                for child in value.values():
                    visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    for e in b["epochs"]:
        service, thread = agent_parts(e["thread"])
        group(dict(path=e["source"], service=service, thread=thread))
    for rec in b["history"]:
        e = b["epochs"][rec["generation"] - 1]
        entries[e["source"]]["calls"].append(rec["action"]["event"])
    for key, packet in b.get("evidence", {}).items():
        group(packet["request"]["log"])["packets"].append(key)
    for value in b.get("role_plans", {}).values():
        visit(value["plan"]["entries"])
    return entries


def check_source(b, info):
    log = info["log"]
    require(transcript(log["path"]) == log, "source identity changed")
    for name in info["calls"]:
        receipt_check(b, name)
    for key in info["packets"]:
        require(evidence_id(resolve_packet(b["evidence"][key]["request"])) == key,
                "source packet changed")
    for ref in info["refs"]:
        role_piece(ref, (ref["address"]["role"],))
    if detached(b) and log["path"] == b["epochs"][-1]["source"] and b["moves"][-1]["pin"]:
        pin = b["moves"][-1]["pin"]
        require(prefix_hash(log_file(log["path"]), pin["bytes"]) == pin["sha256"], "session prefix differs")
    return bool(info["calls"] or info["packets"] or info["refs"])


def recovery_status(root, b):
    check_projection(root, b)
    catalog = source_catalog(b)
    by_file = {}
    severity = ("header_only", "matched", "missing", "changed")
    for name, info in catalog.items():
        try:
            status = "matched" if check_source(b, info) else "header_only"
        except FileNotFoundError:
            status = "missing"
        except (ValueError, OSError, TypeError, KeyError, IndexError, OverflowError):
            status = "changed" if log_file(name).exists() else "missing"
        path = log_file(name)
        by_file[path] = max(by_file.get(path, 0), severity.index(status))
    result = {state: sum(n == i for n in by_file.values()) for i, state in enumerate(severity)}
    out = dict(counts(b), sources=result, logical_sources=len(catalog),
               read_only=read_only(b), transferred_out="departed" in b, moves=len(b.get("moves", [])),
               active_source=not read_only(b) and source_ready(b["epochs"][-1]))
    if detached(b):
        out.update(ticket=b["moves"][-1]["ticket"], prefix_saved=bool(b["moves"][-1]["pin"]))
    return out


def relink_source(root, b, path):
    insist(detached(b), "relink historical files on a read-only restore")
    check_projection(root, b)
    actual = transcript(str(path.absolute()))
    catalog = source_catalog(b)
    found = [k for k, item in catalog.items() if dict(item["log"], path=actual["path"]) == actual]
    insist(found, "this transcript is not in the backup")
    links = dict(b.get("read_links", {}))
    for key in found:
        links[key] = actual["path"]
    token = READ_LINKS.set(links)
    try:
        for key in found:
            matched = check_source(b, catalog[key])
            insist(matched or (key == b["epochs"][-1]["source"] and b["moves"][-1]["pin"]),
                   "header alone cannot establish a link")
    finally:
        READ_LINKS.reset(token)
    b["read_links"] = links
    store_book(root, b)
    return dict(logical_sources=len(found), historical_only=True, writable=False)


def moves_by_position(b):
    result = {}
    for m in b.get("moves", []):
        fields(m, ("at", "root", "ticket", "archive", "previous", "pin"))
        require(type(m["at"]) is int and max(result, default=0) < m["at"] <= len(b["history"])
                and Path(m["root"]).is_absolute() and re.fullmatch("[0-9a-f]{32}", m["ticket"])
                and all(re.fullmatch("[0-9a-f]{64}", m[k]) for k in ("archive", "previous")),
                "invalid placement")
        if m["pin"] is not None:
            pin = m["pin"]
            fields(pin, ("bytes", "sha256"))
            require(type(pin["bytes"]) is int and pin["bytes"] > 0
                    and re.fullmatch("[0-9a-f]{64}", pin["sha256"]), "invalid source boundary")
        result[m["at"]] = m
    return result


def transition_check(rec, mark, previous, current):
    a = rec["action"]
    fields(a, ("op", "event", "project", "ticket", "root"), ("transfer_from",))
    require(a["ticket"] == mark["ticket"] and a["root"] == mark["root"]
            and previous["stop"] == previous["cursor"] and rec["end"] == current["start"]
            and a["op"] == "resume" and mark["pin"] and rec["grant"] is None
            and current["thread"] == previous["thread"]
            and rec["at"] >= mark["pin"]["bytes"] >= previous["cursor"], "invalid restore boundary")


def finish_transfer(root, b, args, rec):
    """Lock the old checkout only when both the command and the native ruling name it."""
    previous = b["moves"][:-1]
    mark = b["moves"][-1]
    old = Path(previous[-1]["root"] if previous else b["root"])
    old_file = private_folder(old) / "book.json"
    if args.transfer_from is None:
        insist("transfer_from" not in rec["action"], "explicit transfer requires --transfer-from")
        if old != root and old_file.exists():
            insist(not old.exists(), "another local checkout still owns the source ledger. Use --transfer-from")
            insist(not old_file.is_symlink() and fingerprint(unique_json(old_file.read_bytes())["book"])
                   == mark["previous"], "the previous local ledger has advanced")
        store_book(root, b)
        return
    insist(old != root and args.transfer_from.resolve(strict=True) == old
           and rec["action"].get("transfer_from") == str(old), "wrong source checkout for transfer")
    import fcntl
    fd = os.open(path_guard(old, old / FOLDER), os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        protected(old_file.parent)
        protected(old_file)
        prior = book_for(old, load_config(old))
        departure = dict(ticket=mark["ticket"], archive=mark["archive"], receipt=rec["hash"])
        already = prior.pop("departed", None)
        insist(already is None or already == departure, "a different destination took over")
        insist(fingerprint(prior) == mark["previous"], "the previous local ledger has advanced")
        validate_snapshot(old, prior)
        if already is None:
            # Disable the former writer before enabling the successor. A retry uses the same event.
            store_book(old, dict(prior, departed=departure))
        store_book(root, b)
    finally:
        os.close(fd)


def check_gap(path, start, end, project, mark):
    """Stale backups must not silently skip later rulings in the original journal."""
    log = actor_log(path)
    if log["service"] != "Codex":
        for rec in agent_actions(log, path, start, end):
            action = rec["action"]
            if action.get("op") == "resume" and (action.get("ticket") == mark["ticket"]
                                                or action.get("root") == mark["root"]):
                continue
            insist(action.get("project") != project or action.get("op") not in ("decide", "handover", "resume"),
                   "the source contains another project ruling")
        return
    with path.open("rb") as f:
        f.seek(start)
        while f.tell() < end:
            row = f.readline()
            insist(row and row.endswith(b"\n") and f.tell() <= end, "invalid source boundary")
            if MARKER not in row:
                continue
            entry = unique_json(row)
            p = entry.get("payload", {})
            if (entry.get("type") == "response_item" and p.get("type") == "custom_tool_call"
                    and p.get("status") == "completed" and p.get("name") == "exec"):
                line = p.get("input", "").partition("\n")[0]
                if line.startswith(MARKER.decode()):
                    action = unique_json(line[len(MARKER):])
                    if action.get("op") == "resume" and (action.get("ticket") == mark["ticket"]
                                                        or action.get("root") == mark["root"]):
                        continue  # A failed attempt for this same restoration can be corrected.
                    insist(action.get("project") != project or action.get("op") not in ("decide", "handover", "resume"),
                           "the source contains another project ruling. Check for a later backup")


def resume_ledger(root, b, args):
    insist(detached(b), "only a read-only restore can resume")
    validate_snapshot(root, b)
    mark = b["moves"][-1]
    old = b["epochs"][-1]
    path = args.session.absolute() if args.session else log_file(old["source"])
    new = epoch(path, len(b["epochs"]) + 1)
    insist(current_actor() == new["thread"] == old["thread"],
           "resume requires the same designated thread")
    pin = mark["pin"]
    insist(pin and prefix_hash(path, pin["bytes"]) == pin["sha256"],
           "cannot match the original designated session prefix")
    links = dict(b.get("read_links", {}))
    links[old["source"]] = str(path)
    token = READ_LINKS.set(links)
    try:
        check_source(b, source_catalog(b)[old["source"]])
    finally:
        READ_LINKS.reset(token)
    b["read_links"] = links
    old["stop"] = old["cursor"]
    new["start"] = new["cursor"] = old["cursor"]
    b["epochs"].append(new)
    rec = accept_event(b, "resume", args.event)
    new["start"] = rec["end"]
    check_gap(path, pin["bytes"], rec["at"], b["project"], mark)
    b["completed"] = args.event
    check_history(b, load_config(root))
    check_projection(root, b)
    finish_transfer(root, b, args, rec)
    return dict(generation=new["generation"], resumed=True, prior_read_only=args.transfer_from is not None,
                authority_changes=0)


def transcript(path):
    logical = text_field(path)
    path = log_file(logical)
    require(path.is_absolute() and path.suffix == ".jsonl" and path.is_file()
            and not path.is_symlink(), "need an absolute local JSONL transcript")
    with path.open("rb") as src:
        first = unique_json(src.readline())
    require(isinstance(first, dict), "missing session header")
    if first.get("type") == "tabulex_session":
        return dict(actor_log(path), path=logical)
    if first.get("type") == "session_meta":
        service, thread = "Codex", first["payload"]["id"]
    else:
        service, thread = "Claude", first["sessionId"]
    require(UUID_RX.fullmatch(thread) and path.name.endswith(thread + ".jsonl"), "session header mismatch")
    return {"path": logical, "service": service, "thread": thread}


def stamp(when):
    from datetime import datetime
    dt = datetime.fromisoformat(text_field(when).replace("Z", "+00:00"))
    require(dt.tzinfo is not None, "timestamp needs a timezone")
    return dt


def paste_payload(blocks):
    """Isolate one native Claude paste. Never pass reminders or pasted text to the reply reader."""
    if not isinstance(blocks, list) or len(blocks) not in (1, 2) or not all(
            isinstance(x, dict) and x.get("type") == "text" and isinstance(x.get("text"), str) for x in blocks):
        return None
    if len(blocks) == 2:
        s = blocks[0]["text"].strip()
        while s.startswith("<system-reminder>"):
            _, end, s = s.partition("</system-reminder>")
            if not end:
                return None
            s = s.strip()
        if s:
            return None
    match = re.fullmatch(r'\s*<pasted_content id="([\w-]+)">\r?\n(.*?)\r?\n</pasted_content id="\1">\s*',
                         blocks[-1]["text"], re.S)
    if match and match[2].strip() and not re.search(r"</?(?:pasted_content|system-reminder)\b", match[2]):
        return match[2]


def event_content(log, raw, *, paste=False):
    """Only native dialogue and process envelopes, never a summary or tool payload as human speech."""
    row = json.loads(raw)
    if not isinstance(row, dict):
        return None
    if log["service"].startswith("agent/"):
        return portable_event(log, row)
    cdx = log["service"] == "Codex"
    if cdx:
        if row.get("type") != "response_item":
            return None
        p = row["payload"]
        kind = p.get("type")
        if kind in ("function_call", "custom_tool_call", "function_call_output", "custom_tool_call_output"):
            return ("result" if kind.endswith("_output") else "call", p.get("call_id"), row["timestamp"], p)
        if kind != "message":
            return None
        mid = p.get("id")
    else:
        if (row.get("sessionId") != log["thread"] or row.get("type") not in ("user", "assistant")
                or any(row.get(k) for k in ("isSidechain", "isMeta", "isCompactSummary", "isVisibleInTranscriptOnly"))):
            return None
        mid, p = row.get("uuid"), row["message"]
        if row["type"] != p.get("role"):
            return None
        blocks = p.get("content")
        if isinstance(blocks, list) and len(blocks) == 1 and isinstance(blocks[0], dict):
            x = blocks[0]
            if row["type"] == "assistant" and x.get("type") == "tool_use":
                return "call", x.get("id"), row["timestamp"], x
            if row["type"] == "user" and x.get("type") == "tool_result":
                return "result", x.get("tool_use_id"), row["timestamp"], x
        if row["type"] == "user" and (row.get("origin") or {}).get("kind") != "human":
            return None
        if mid and row["type"] == "user" and paste and (body := paste_payload(blocks)):
            return "paste", mid, row["timestamp"], body
    role, content = p.get("role"), p.get("content")
    if not mid or role not in ("user", "assistant"):
        return None
    if isinstance(content, str) and not cdx:
        value = content
    elif isinstance(content, list):
        allowed = (("input_text",) if role == "user" else ("output_text",)) if cdx else ("text",)
        value = "\n".join(q["text"] for q in content if isinstance(q, dict) and q.get("type") in allowed)
    else:
        return None
    if not value.strip() or (role == "user" and value.lstrip().startswith(NON_HUMAN)):
        return None
    return role, mid, row["timestamp"], value


def address(log, at, raw, event):
    role, mid, when, _ = event
    return dict(thread=log["thread"], at=at, role=role, id=text_field(mid), time=text_field(when), sha256=digest(raw))


def nearby(events, target, depth):
    """A short menu. A recent item is not evidence of what the operator adopted."""
    require(type(depth) is int and depth >= 0, "invalid depth")
    idx = [i for i, r in enumerate(events) if r["id"] == target and r["role"] == "user"]
    require(len(idx) == 1, "ambiguous or absent reply")
    acc, last = [], None
    for a in reversed(events[:idx[0]]):
        if len(acc) == depth:
            break
        if a["role"] == "assistant" and last is None:
            last = a
        elif a["role"] == "user":
            acc.append([a, last] if last else [a])
            last = None
    if last and len(acc) < depth:
        acc.append([last])
    return acc


def locate(query):
    fields(query, ("path",), ("first", "last", "targets", "depth", "process", "pastes"))
    pastes = []
    require(type(query.get("pastes", False)) is bool, "invalid pastes option")
    log = transcript(query["path"])
    first, last = query.get("first", 1), query.get("last", sys.maxsize)
    require(type(first) is int and type(last) is int and 1 <= first <= last, "invalid scan interval")
    events, process, seen, unpaired = [], [], set(), 0
    with log_file(log["path"]).open("rb") as src:
        at = 0
        for n, raw in enumerate(src, 1):
            if n > last:
                break
            pos, at = at, at + len(raw)
            if n < first or not raw.endswith(b"\n"):
                continue
            if n > 1 and log["service"] == "Codex" and b'"session_meta"' in raw[:120]:
                require(json.loads(raw).get("type") != "session_meta", "another session header")
            if not (evt := event_content(log, raw, paste=query.get("pastes", False))):
                continue
            role, mid, when, body = evt
            if role in ("call", "result"):
                if not query.get("process"):
                    continue
                if not mid:
                    unpaired += 1
                    continue
                entry = {"line": n, "address": address(log, pos, raw, evt)}
                if role == "call":
                    entry["tool"] = body.get("name")
                process.append(entry)
            else:
                require(mid not in seen, "duplicate native message ID")
                seen.add(mid)
                (pastes if role == "paste" else events).append({"line": n, "address": address(log, pos, raw, evt)})
    dialogue = [e["address"] for e in events]
    targets = query.get("targets", [])
    require(isinstance(targets, list), "expected target IDs")
    menu = {k: nearby(dialogue, text_field(k), query.get("depth", 4)) for k in targets}
    return {"log": log, "events": events, "process": process, "menu": menu, "unaddressable": unpaired,
            **({"pastes": pastes} if query.get("pastes") else {})}


def fetch_event(log, addr, role):
    fields(addr, ("thread", "id", "at", "role", "time", "sha256"))
    at = addr["at"]
    require(type(at) is int and at >= 0 and addr["thread"] == log["thread"] and addr["role"] == role,
            "wrong session, role or offset")
    with log_file(log["path"]).open("rb") as f:
        if at:
            f.seek(at - 1)
            require(f.read(1) == b"\n", "offset is not a record boundary")
        raw = f.readline()
    require(raw.endswith(b"\n") and digest(raw) == addr["sha256"], "record missing or changed")
    evt = event_content(log, raw, paste=role == "paste")
    require(evt and address(log, at, raw, evt) == addr, "native event mismatch")
    stamp(evt[2])
    return evt[3]


def precedes(a, b):
    require(a["thread"] == b["thread"] and a["at"] < b["at"]
            and stamp(a["time"]) <= stamp(b["time"]), "source order or session mismatch")


def excerpts(text, spec):
    lines, spans, after = text.splitlines(keepends=True), [], 0
    if spec == "*":
        return [{"first": 1, "last": len(lines), "text": text}]
    for part in text_field(spec).split(","):
        m = re.fullmatch(r"([1-9][0-9]*)(?:-([1-9][0-9]*))?", part)
        require(m, "invalid line selection")
        start, stop = int(m[1]), int(m[2] or m[1])
        require(after < start <= stop <= len(lines), "out-of-bounds, repeated or reversed lines")
        spans.append(dict(first=start, last=stop, text="".join(lines[start - 1:stop])))
        after = stop
    require(any(x["text"].strip() for x in spans), "empty selection")
    return spans


def question_pairs(log, spec, text):
    """A form transcribes two different speakers. Match the original question by call and item ID."""
    match = re.fullmatch(r"<" + FORM_TAG + r">\s*(.*?)\s*</" + FORM_TAG + ">", text.strip(), re.S)
    require(match and log["service"] == "Codex", "unrecognized form")
    data = unique_json(match[1])
    require(isinstance(data, list) and data, "missing form answers")
    origins, answers, seen = {}, [], set()
    for addr in spec.get("questions", []):
        precedes(addr, spec["address"])
        call = fetch_event(log, addr, "call")
        require(call["type"] == "function_call" and call["name"] == "request_user_input_async"
                and call.get("status") == "completed" and addr["id"] not in origins, "invalid question call")
        origins[addr["id"]] = unique_json(call["arguments"])["questions"]
    ids = spec.get("select")
    require(ids is None or (isinstance(ids, list) and ids and all(isinstance(x, str) for x in ids)
                           and len(ids) == len(set(ids))), "invalid item selection")
    used = set()
    for x in data:
        fields(x, ("questionItemId", "question", "answer"))
        key = text_field(x["questionItemId"])
        tag, uid, index = unique_json(key)
        require(tag == "request_user_input_async" and uid in origins and type(index) is int
                and 0 <= index < len(origins[uid]) and (uid, index) not in seen, "unmatched question ID")
        seen.add((uid, index))
        used.add(uid)
        title = origins[uid][index]["title"]
        require(isinstance(title, str) and title.strip() and x["question"] == title
                and isinstance(x["answer"], str) and x["answer"].strip(), "question changed or answer missing")
        if ids is None or key in ids:
            answers.append(dict(id=key, question=title, answer=x["answer"]))
    require(used == origins.keys() and (ids is None or len(answers) == len(ids)), "question selection mismatch")
    return answers


def read_excerpt(log, spec, role):
    fields(spec, ("address",), ("lines", "questions", "select"))
    a = spec["address"]
    text = fetch_event(log, a, role)
    if role == "user" and text.lstrip().startswith("<" + FORM_TAG):
        require("lines" not in spec, "select form items by ID")
        return {"address": a, "pairs": question_pairs(log, spec, text)}
    require("questions" not in spec and "select" not in spec, "unexpected form selector")
    return {"address": a, "spans": excerpts(text, spec.get("lines", "*"))}


def process_pair(log, pair, reply):
    fields(pair, ("call",), ("result",))
    call = pair["call"]
    act = fetch_event(log, call, "call")
    require(act.get("name") != "request_user_input_async", "link questions to the answer")
    entry = {"tool": text_field(act["name"]), "call": call, "has_result": False}
    if "result" in pair:
        result = pair["result"]
        out = fetch_event(log, result, "result")
        precedes(call, result)
        expected = "tool_result" if act["type"] == "tool_use" else act["type"] + "_output"
        require(call["id"] == result["id"] and out["type"] == expected,
                "result belongs to a different call")
        entry.update(result=result, has_result=True)
        if type(out.get("is_error")) is bool:
            entry["reported_error"] = out["is_error"]
    for name in ("call", "result"):
        if name in pair:
            entry[name + "_phase"] = "before" if pair[name]["at"] < reply["at"] else "after"
    return entry


def resolve_packet(req):
    """Open just the requested records. The packet's content ID pins slices, answers, process and order."""
    fields(req, ("log", "reply"), ("prior", "process"))
    log = transcript(req["log"]["path"])
    require(log == req["log"], "different transcript")
    reply = read_excerpt(log, req["reply"], "user")
    prior, used = [], {reply["address"]["id"]}
    for spec in req.get("prior", []):
        addr = spec["address"]
        role = addr["role"]
        require(role in ("user", "assistant") and addr["id"] not in used, "repeated or invalid prior message")
        used.add(addr["id"])
        if prior:
            precedes(prior[-1]["address"], addr)
        precedes(addr, reply["address"])
        prior.append(read_excerpt(log, spec, role))
    process = [process_pair(log, pair, reply["address"]) for pair in req.get("process", [])]
    require(len({p["call"]["id"] for p in process}) == len(process), "repeated process link")
    return {"request": req, "prior": prior, "reply": reply, "process": process}


def evidence_id(packet):
    return fingerprint(packet)


def packet_refs(b, items):
    result = {}
    for item in items:
        if "evidence" in item:
            key = item["evidence"]
            packet = b.get("evidence", {}).get(key)
            require(packet and evidence_id(packet) == key, "unregistered or changed private evidence")
            result[key] = packet
    return result


def sources_status(b, keys):
    require(isinstance(keys, list) and keys and all(isinstance(k, str) for k in keys), "expected evidence IDs")
    statuses = {}
    for key in keys:
        packet = b.get("evidence", {}).get(key)
        require(packet and evidence_id(packet) == key, "unknown or changed private evidence")
        try:
            same = evidence_id(resolve_packet(packet["request"])) == key
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            same = False
        statuses[key] = "matched" if same else "unavailable-or-changed"
    return statuses


def evidence_cli(root, b, cmd):
    data = unique_json(sys.stdin.read())
    if cmd == "locate":
        return locate(data)
    if cmd == "inspect":
        if isinstance(data, dict):
            fields(data, ("item",))
            item = b["rows"][data["item"]]["item"]
            packets = packet_refs(b, [item])
            return {"item": item, "evidence": packets,
                    "status": sources_status(b, list(packets)) if packets else {}}
        return sources_status(b, data)
    require(isinstance(data, list) and data, "expected a non-empty list of source requests")
    packets = [resolve_packet(req) for req in data]
    ids = [evidence_id(packet) for packet in packets]
    if cmd == "resolve":
        return {"ids": ids, "packets": packets}
    require(cmd == "collect", "unknown source command")
    check_projection(root, b)
    cache = b.setdefault("evidence", {})
    cache.update(zip(ids, packets))
    store_book(root, b)
    return {"ids": ids, "stored": len(cache)}



def rekey_pending(b, config, plan):
    """Retitle only unpublished IDs in a reviewed snapshot, preserving the evidence and the old drafts."""
    fields(plan, ("batch", "rekey"))
    batch = b["batches"].get(plan["batch"])
    changes = plan["rekey"]
    require(batch and batch["generation"] == b["epochs"][-1]["generation"]
            and isinstance(changes, dict) and changes, "need a current batch for new IDs")
    items = []
    for old, new in changes.items():
        revision = batch["queue"].get(old)
        require(revision and revision == b["queue"].get(old) and new not in b["queue"],
                "pending revision missing or new ID occupied")
        item = b["drafts"][revision]
        require(item["id"] == old and ID.fullmatch(text_field(new))
                and old.rsplit("_", 2)[-2:] == new.rsplit("_", 2)[-2:], "change only the draft topic")
        items.append(dict(item, id=new))
    stored = capture(b, config, items)
    for old, new in changes.items():
        b.setdefault("rekeyed", {})[old] = dict(batch=plan["batch"], old=b["queue"].pop(old),
                                               replacement=new, revision=stored[new])
    return stored


def shared_topics(snapshot):
    groups = {}
    for key in snapshot:
        groups.setdefault(key.rsplit("_", 2)[0], []).append(key)
    return [keys for keys in groups.values() if len(keys) > 1]


MARKER = b"// TABULEX "
REVIEW_COMMANDS = ("bind", "capture", "inbox", "decide", "handover", "trail", "pending") + SOURCE_TOOLS + ("handoff", "lineage", "inventory", "inherit-plan", "inheritance", "basis-plan", "roles-plan", "roles", "relay-search") + TRANSFER
UUID_RX = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
EVENT_RX = re.compile(r"[A-Za-z0-9_-]{8,80}")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def fingerprint(value):
    return digest(canonical(value).encode())


def unique_json(text):
    def pairs(items):
        d = dict(items)
        require(len(d) == len(items), "duplicate field")
        return d
    return json.loads(text, object_pairs_hook=pairs)


def fields(value, needed, optional=()):
    require(isinstance(value, dict) and set(needed) <= value.keys() <= set(needed) | set(optional),
            "invalid fields; expected " + ", ".join(needed) + " (optional: " + ", ".join(optional) + ")")


def text_field(s):
    require(isinstance(s, str) and s.strip() and all(c.isprintable() for c in s), "expected one line of text")
    return s


def private_folder(root):
    return root.parent / ".tabulex-private" / digest(os.fsencode(root))[:32]


def path_guard(root, path):
    rel = path.relative_to(root)
    require(".." not in rel.parts, "unsafe path")
    here = root
    for part in rel.parts:
        here /= part
        require(not here.is_symlink(), "symbolic link in a managed path")
    return path


def write_atom(path, raw):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if isinstance(raw, Path):
        # The file is staged on the same volume. Never replace a concurrent writer.
        os.link(raw, path)
        sync_directory(path.parent)
        raw.unlink()
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(raw)
        tmp.flush()
        os.fsync(tmp.fileno())
    try:
        os.replace(tmp.name, path)
        sync_directory(path.parent)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def store_book(root, b):
    file = path_guard(root.parent, private_folder(root) / "book.json")
    write_atom(file, canonical(dict(book=b, checksum=fingerprint(b))).encode() + b"\n")


def book_for(root, config):
    folder = path_guard(root.parent, private_folder(root))
    key = config.get("trust-project")
    if not folder.exists() and "trust-project" not in config:
        return None
    path = path_guard(root.parent, folder / "book.json")
    require(path.is_file(), "missing private review history")
    obj = unique_json(path.read_bytes())
    b = obj["book"]
    require(fingerprint(b) == obj["checksum"] and current_root(b) == str(root) and key == b["project"],
            "review history, project or binding mismatch")
    check_history(b, config)
    return b


def record_map(root):
    for p in (FOLDER, INACTIVE, FOLDER + "/areas"):
        path_guard(root, root / p)
    return {p.relative_to(root).as_posix(): digest(path_guard(root, p).read_bytes()) for p in record_files(root)}


# The existing Codex identity remains byte-for-byte compatible. Other identities
# include a provider namespace even if the local identifiers happen to coincide.
def portable_name(name):
    require(isinstance(name, str) and re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", name)
            and name not in ("codex", "claude", "agent"), "invalid adapter name")
    return name


def agent_key(service, value):
    if service in ("Codex", "Claude"):
        require(UUID_RX.fullmatch(value), "invalid session ID")
        return value if service == "Codex" else "claude/" + value
    require(service.startswith("agent/") and re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", value),
            "invalid adapter session ID")
    return "agent/" + portable_name(service[6:]) + "/" + value


def agent_parts(key):
    if "/" not in key:
        return "Codex", key
    prefix, _, value = key.rpartition("/")
    return ("Claude" if prefix == "claude" else prefix), value


def runtime_service():
    if os.environ.get("TABULEX_AGENT"):
        return "agent/" + portable_name(os.environ["TABULEX_AGENT"])
    if os.environ.get("CLAUDE_CODE_SESSION_ID"):
        return "Claude"
    return "Codex"


def current_actor():
    service = runtime_service()
    var = {"Codex": "CODEX_THREAD_ID", "Claude": "CLAUDE_CODE_SESSION_ID"}.get(service, "TABULEX_SESSION_ID")
    try:
        return agent_key(service, os.environ.get(var, ""))
    except (TypeError, ValueError):
        return ""


def actor_home(service):
    if service == "Codex":
        return Path(os.environ.get("CODEX_HOME") or Path.home()/".codex")
    if service == "Claude":
        return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home()/".claude")
    return Path(os.environ.get("TABULEX_HOME") or Path.home()/".local/share/tabulex") / portable_name(service[6:])


def actor_log(path):
    logical = str(path)
    require(path.is_absolute() and path.is_file() and not path.is_symlink(), "need an absolute, local session log")
    with path.open("rb") as f:
        first = unique_json(f.readline())
    if first.get("type") == "session_meta":
        service, thread = "Codex", first["payload"]["id"]
        require(path.name.endswith("-"+thread+".jsonl"), "session header and file disagree")
    elif first.get("type") == "tabulex_session":
        fields(first, ("type","version","agent","session"))
        require(first["version"] == 1 and path.suffix == ".jsonl", "unsupported adapter format")
        service, thread = "agent/" + portable_name(first["agent"]), first["session"]
    else:
        service, thread = "Claude", first["sessionId"]
        require(path.name.endswith(thread+".jsonl"), "session header and file disagree")
    agent_key(service, thread)
    return dict(path=logical, service=service, thread=thread)


def portable_event(log, row):
    if (row.get("session") != log["thread"] or row.get("agent") != log["service"][6:]
            or row.get("type") not in ("user", "assistant", "tool_completed", "notice")):
        return None
    role, when = row["type"], row["timestamp"]
    stamp(when)
    if role in ("assistant", "user", "notice"):
        fields(row, ("type","session","agent","id","timestamp","origin","text"))
        value = row["text"]
        if row["origin"] != {"user":"human","assistant":"assistant","notice":"host"}[role]:
            return None
        if not isinstance(value,str) or not value.strip() or (role=="user" and value.lstrip().startswith(NON_HUMAN)):
            return None
        if role != "notice":
            return role, text_field(row["id"]), when, value
    else:
        fields(row, ("type","session","agent","id","timestamp","origin","status","name","input"))
        if row["origin"] == "host" and row["status"] == "completed":
            return "call", text_field(row["id"]), when, row
    return None


def human_record(log, raw):
    """Return (address, body, blocks). A tool result or a quote cannot designate a reviewer."""
    event = event_content(log, raw)
    if not event or event[0] != "user":
        return None
    row = unique_json(raw)
    service = log["service"]
    if service == "Claude":
        body = row["message"]["content"]
        blocks = body if isinstance(body, list) else [body]
        if isinstance(body, list) and not all(c.get("type") == "text" for c in blocks):
            return None
    elif service == "Codex":
        blocks = row["payload"]["content"]
    else:
        blocks = [event[3]]
    return event[1], event[3], blocks


def agent_actions(log, path, start, end=None, grant=None):
    """Normalize completed host actions without copying or rewriting the source log."""
    source = None
    pending = {}
    with path.open("rb") as stream:
        stream.seek(start)
        while end is None or stream.tell() < end:
            pos = stream.tell()
            raw = stream.readline()
            if not raw or not raw.endswith(b"\n"):
                require(end is None, "invalid source boundary")
                break
            require(end is None or stream.tell() <= end, "invalid source boundary")
            row = unique_json(raw)
            require(not pos or row.get("type") not in ("tabulex_session","session_meta"), "multiple headers")
            if log["service"] == "Claude":
                if "sessionId" in row:
                    require(row["sessionId"] == log["thread"], "foreign record")
            elif pos:
                require(row.get("agent") == log["service"][6:] and row.get("session") == log["thread"],
                        "foreign record")
            event = event_content(log, raw)
            if not event:
                continue
            role, call, when, body = event
            if role == "user":
                if grant and human_record(log, raw) and call == grant:
                    require(not source, "ambiguous user reference")
                    source = dict(at=pos, id=grant, sha256=digest(raw))
                continue
            if log["service"] == "Claude":
                if role == "call" and body.get("name") == "Bash":
                    line = body["input"]["command"].partition("\n")[0]
                    if line.startswith("# TABULEX "):
                        require(call not in pending, "duplicate tool invocation")
                        pending[call] = (pos, raw, line[10:], source)
                    continue
                if role != "result" or call not in pending:
                    continue
                pos, invocation, payload, linked = pending.pop(call)
                if body.get("is_error", False) is not False or row.get("isApiErrorMessage"):
                    continue
                proof = fingerprint([digest(invocation), digest(raw)])
            else:
                if role != "call" or body["name"] != "tabulex" or not body["input"].startswith(MARKER.decode()):
                    continue
                payload = body["input"].partition("\n")[0][len(MARKER):]
                linked, proof = source, digest(raw)
            action = unique_json(payload)
            require(isinstance(action, dict), "invalid action")
            yield dict(action=action, at=pos, end=stream.tell(), timestamp=when,
                       call=text_field(call), hash=proof, grant=linked)


def adapter_user(log, path):
    last = None
    with path.open("rb") as stream:
        while True:
            pos = stream.tell()
            raw = stream.readline()
            if not raw:
                break
            need(raw.endswith(b"\n"), "Incomplete session record.")
            row = unique_json(raw)
            if row.get("type") != "user":
                continue
            if log["service"] == "Claude":
                content = row.get("message", {}).get("content")
                if isinstance(content, list) and content and all(x.get("type") == "tool_result" for x in content):
                    continue
            last = None
            human = human_record(log, raw)
            if human and not human[1].lstrip().startswith(("<", "# Files ")):
                last = (dict(id=text_field(human[0]), at=pos, sha256=digest(raw)), human[1], human[2])
    need(last, "Require the latest direct owner message.")
    return last


def identify(path):
    log = actor_log(path)
    return agent_key(log["service"], log["thread"])


def user_evidence(p):
    return (p.get("type") == "message" and p.get("role") == "user" and
            any(c.get("type") == "input_text" and c.get("text", "").strip() for c in p.get("content", [])))


def read_action(path, name, start, grant=None):
    """Read only native, top-level completed tool calls, never quoted markers in prose or output."""
    require(EVENT_RX.fullmatch(name), "invalid event ID")
    log = actor_log(path)
    if log["service"] != "Codex":
        matches = [r for r in agent_actions(log, path, start, grant=grant) if r["action"].get("event") == name]
        require(len(matches) == 1 and (not grant or matches[0]["grant"]),
                "missing or ambiguous completed action or preceding designation")
        return matches[0]
    result = None
    source = None
    with path.open("rb") as f:
        f.seek(start)
        while True:
            pos = f.tell()
            raw = f.readline()
            if not raw or not raw.endswith(b"\n"):
                break
            if (MARKER not in raw and (not grant or grant.encode() not in raw)
                    and b'"session_meta"' not in raw[:120]):
                continue
            row = json.loads(raw)
            require(row.get("type") != "session_meta" or pos == 0, "multiple session headers")
            if row.get("type") != "response_item":
                continue
            p = row["payload"]
            if grant and p.get("id") == grant and user_evidence(p):
                require(not source, "ambiguous user reference")
                source = {"id": grant, "sha256": digest(raw), "at": pos}
            if (p.get("type"), p.get("status"), p.get("name")) != ("custom_tool_call", "completed", "exec"):
                continue
            line = p.get("input", "").partition("\n")[0]
            if not line.startswith(MARKER.decode()):
                continue
            try:
                data = unique_json(line[len(MARKER):])
            except ValueError:
                continue
            if not isinstance(data, dict) or data.get("event") != name:
                continue
            require(not result, "duplicate event marker")
            require(not grant or source and source["at"] < pos, "missing preceding user designation")
            result = {"action": data, "at": pos, "end": f.tell(), "timestamp": row["timestamp"],
                      "call": text_field(p["call_id"]), "hash": digest(raw), "grant": source}
    require(result, "no matching completed call in the designated session; no change")
    return result


def epoch(path, number):
    actor = identify(path)
    info = path.stat()
    return {"thread": actor, "source": str(path), "generation": number,
            "inode": [info.st_dev, info.st_ino], "start": info.st_size, "cursor": info.st_size}


def accept_event(b, op, name, grant=None):
    e = b["epochs"][-1]
    path = Path(e["source"])
    info = path.stat()
    require([info.st_dev, info.st_ino] == e["inode"] and info.st_size >= e["cursor"]
            and identify(path) == e["thread"], "session file replaced, truncated or misidentified")
    start = 0 if op == "bind" else e["start"]
    receipt = read_action(path, name, start, grant)
    a = receipt["action"]
    require(a.get("op") == op and a.get("project") == b["project"], "wrong operation or project")
    require(receipt["at"] >= e["cursor"] and not any(
        z["action"]["event"] == name or z["call"] == receipt["call"] for z in b["history"]),
        "stale or repeated call")
    if grant:
        require((a.get("grant") == grant or (op == "bind" and "proof" in a))
                and receipt["grant"]["at"] >= e["cursor"], "stale user designation")
    receipt["generation"] = e["generation"]
    receipt["thread"] = e["thread"]
    b["history"].append(receipt)
    e["cursor"] = receipt["end"]
    return receipt


def verify_paths(root, b):
    cfg = path_guard(root, root / FOLDER / "config.yml")
    require(digest(cfg.read_bytes()) == b["config"], "bound config changed outside the review")
    current = record_map(root)
    old = b["legacy"]
    require(all(current.get(p) == h for p, h in old.items()), "baseline decision changed outside review")
    return {p: h for p, h in current.items() if p not in old}


def check_projection(root, b):
    managed = verify_paths(root, b)
    require(managed == b["applied"], "unreviewed or missing decision file; run inbox and compare the files")
    require(not b.get("pending"), "a recorded ruling awaits projection; run build")
    previous = projected_pages(root, b)
    require(page_snapshot(root, previous) == previous, "changed or missing generated page; review before build")


def bind_project(root, args, *, chosen=None):
    config = load_config(root)
    need(chosen is not None or "initial-appointment" not in config,
         "Use the project appointment phrase with trust --prepare --phrase.")
    require(not book_for(root, config), "already bound; use handover")
    require(not path_guard(root, root / VIEW).exists(), "reserved TABULEX-REVIEW.json already exists")
    require(args.session and args.grant and args.event and args.project, "bind needs session, project, grant and event")
    require(EVENT_RX.fullmatch(args.project), "invalid project ID")
    path = args.session.absolute()
    e = epoch(path, 1)
    require(current_actor() == e["thread"], "initial binding must run in its designated thread")
    e["start"] = e["cursor"] = 0
    b = {"root": str(root), "format": 1, "project": args.project, "epochs": [e], "history": [],
         "legacy": record_map(root), "applied": {}, "queue": {}, "drafts": {}, "batches": {}, "rows": {}}
    receipt = accept_event(b, "bind", args.event, args.grant)
    if chosen is None:
        fields(receipt["action"], ("op", "event", "project", "grant", "root"))
        require(receipt["action"]["root"] == str(root), "binding is for a different checkout")
    else:
        grant, message, blocks = chosen
        need(receipt["grant"] == grant, "The selected owner message changed.")
        check_choice(root, config, receipt["action"]["choice"], message, blocks)
    e["start"] = e["cursor"]
    report = check(root)
    require(not report.errors, "baseline failed check: " + " | ".join(report.errors))
    cfg = path_guard(root, root / FOLDER / "config.yml")
    raw = binding_bytes(root, args.project)
    b["config"] = digest(raw)
    b["completed"] = args.event
    b["pages"] = projected_pages(root, b)
    if chosen is None:
        store_book(root, b)
    else:
        verify_appointment(b, receipt)
        check_history(b, config)
        need(latest_user(path)[0] == grant, "The latest owner message changed during setup.")
        folder = path_guard(root.parent, private_folder(root))
        folder.mkdir(mode=0o700, parents=True, exist_ok=False)
        try:
            protected(folder)
            raw_book = (canonical(dict(book=b, checksum=fingerprint(b))) + "\n").encode()
            install_private(folder / "book.json", raw_book)
        except BaseException:
            try:
                folder.rmdir()  # only our own empty directory, never a saved receipt
            except OSError:
                pass
            raise
    write_atom(cfg, raw)
    return {"project": args.project, "generation": 1, "baseline": len(b["legacy"]), "bound": True}


def handover(root, b, args):
    require(args.session and args.grant, "handover needs next session and a new user designation")
    last = b["history"][-1]
    if last["action"]["event"] == args.event:
        e = b["epochs"][-1]
        require(last["action"]["op"] == "handover" and last["action"]["grant"] == args.grant
                and str(args.session.absolute()) == e["source"] and source_ready(e),
                "wrong handover replay")
        return {"generation": e["generation"], "project": b["project"], "already_applied": True}
    e = epoch(args.session.absolute(), len(b["epochs"]) + 1)
    rec = accept_event(b, "handover", args.event, args.grant)
    fields(rec["action"], ("op", "event", "project", "grant", "next"))
    require(rec["action"]["next"] == e["thread"] != rec["thread"], "wrong successor")
    previous = b["epochs"][-1]
    previous["stop"] = rec["end"]
    # Ignore successor events written while the transfer was being checked.
    require(source_ready(e), "successor source is unavailable")
    e["cursor"] = e["start"] = args.session.stat().st_size
    b["epochs"].append(e)
    b["completed"] = args.event
    store_book(root, b)
    return {"generation": e["generation"], "project": b["project"]}


def valid_item(item, config):
    fields(item, ("id", "title", "scope", "area", "rule"), ("source", "evidence", "unavailable"))
    require(not ("evidence" in item and "unavailable" in item), "ambiguous evidence status")
    for value in item.values():
        text_field(value)
    k = item["id"]
    m = ID.fullmatch(k)
    require(m and is_date(day_of(m[1])) and not is_future(day_of(m[1])), "invalid or future decision ID")
    require(item["area"] in config["areas"], "unknown area")
    require(not any(x in item["title"] for x in "<>"), "unsafe title")
    return item


def outstanding(b):
    return {k: b["drafts"][v] for k, v in b["queue"].items()}


def reserve(b, key):
    require(key not in b.get("rekeyed", {}), "retired draft ID")
    paths = {Path(p).stem for p in b["legacy"]}
    require(key not in paths and key not in b["rows"], "ID already in use; use a new ID")


def capture(b, config, entries):
    require(isinstance(entries, list) and entries, "expected a non-empty candidate list")
    stored = {}
    for draft in entries:
        item = valid_item(draft, config)
        key = item["id"]
        packet_refs(b, [item])
        reserve(b, key)
        require(key not in stored, "two candidates have the same ID")
        rev = fingerprint([b["project"], item])
        if key in b["queue"] and b["queue"][key] != rev:
            require(rev not in b["drafts"], "retired revision: give this draft a new ID")
        b["drafts"][rev] = item
        stored[key] = rev
    b["queue"].update(stored)
    return stored


def freeze(b):
    snapshot = dict(b["queue"])
    if not snapshot:
        return {"waiting": 0, "items": []}
    key = fingerprint([b["project"], b["epochs"][-1]["generation"], snapshot])
    b["batches"].setdefault(key, {"queue": snapshot, "generation": b["epochs"][-1]["generation"],
                                 "offset": Path(b["epochs"][-1]["source"]).stat().st_size})
    items = list(outstanding(b).values())
    result = {"waiting": len(snapshot), "batch": key, "items": items}
    if groups := shared_topics(snapshot):
        result["shared_topics"] = groups
    if linked := packet_refs(b, items):
        result["evidence"] = linked
    return result


def day_of(stamp):
    return stamp[:4] + "-" + stamp[4:6] + "-" + stamp[6:]


def last_action(row):
    return row.get("head", row["event"])


def state_of(row):
    if row.get("next"):
        return "superseded"
    if row.get("retired"):
        return "retired"
    if row.get("held"):
        return "held"
    return "active" if row["verdict"] in ("operator", "session") else row["verdict"]


# A role is a provenance finding, not an authority transition. Freeze source addresses,
# not transcript copies. History replay uses the frozen findings, live audit reopens the sources.
def role_pin(b, unit):
    key, sep, n = text_field(unit).rpartition("#")
    if sep:
        group = b.get("inheritance", {}).get(key, [])
        require(re.fullmatch("[1-9][0-9]*", n) and int(n) <= len(group), "unknown rule")
        row = group[int(n)-1]
        sha, head = row["hash"], row["head"]
    else:
        require(unit in b["rows"], "unknown decision")
        row = b["rows"][unit]
        sha, head = digest(row["item"]["rule"].encode()), last_action(row)
    adopting_event = None
    if row["verdict"] == "session":
        if sep:
            for rec in b["history"]:
                if rec["action"].get("authority", {}).get(unit, {}).get("verdict") == "session":
                    adopting_event = rec["action"]["event"]
                if rec["action"]["event"] == head:
                    break
        else:
            adopting_event = row["event"]
    return dict(sha256=sha, head=head, verdict=row["verdict"], adopting_event=adopting_event,
                previous=b.get("roles", {}).get(unit))


def role_piece(ref, allowed):
    fields(ref, ("log", "address"), ("lines", "questions", "select", "item"))
    log, a = ref["log"], ref["address"]
    require(log == transcript(log["path"]), "source header changed")
    role = a["role"]
    require(role in allowed, "invalid speaker for this role")
    spec = {k: v for k, v in ref.items() if k != "log"}
    if role == "call":
        fields(spec, ("address", "item"))
        call = fetch_event(log, a, role)
        require(log["service"] == "Codex" and call["type"] == "function_call"
                and call["name"] == "request_user_input_async" and call.get("status") == "completed",
                "not a completed question")
        questions, i = unique_json(call["arguments"])["questions"], spec["item"]
        require(type(i) is int and 0 <= i < len(questions), "invalid question index")
        text = questions[i]["title"]
        require(isinstance(text, str) and text.strip(), "empty question")
        return text
    if role == "user" and log["service"] == "Claude":
        require(not fetch_event(log, a, role).lstrip().startswith("<pasted_content"),
                "a native paste can only be used as a relay")
    view = read_excerpt(log, spec, role)
    if "pairs" in view:
        require(allowed == ("user",) and len(view["pairs"]) == 1, "select just one reply, never the whole form")
        return view["pairs"][0]
    require(len(view["spans"]) == 1, "select one continuous passage per role")
    return view["spans"][0]["text"]


def role_order(left, right):
    a, b = left["address"], right["address"]
    if a["thread"] == b["thread"]:
        precedes(a, b)
    else:
        require(stamp(a["time"]) < stamp(b["time"]), "cross-session order not established")


def relay_match(draft, via, service):
    """Compare complete selected lines. Only the receiving Codex input may have display escaping."""
    src, dst = draft.splitlines(), via.splitlines()
    require(len(src) == len(dst) and any(x.strip() for x in src), "missing or extra relay lines")
    for label, lines in relay_forms(dst, service):
        if lines == src:
            return label
    raise ValueError("forwarded content differs")


def relay_forms(lines, service):
    yield "same-lines", lines
    if service != "Codex":
        return
    def unescape(line):
        if line.startswith("&#x20;"):
            line = " " + line[6:]
        line = re.sub(r"^(\d+)\\\.", r"\1.", line)
        return re.sub(r"\\([~_*])", r"\1", line.removesuffix("\\"))
    yield "codex-formatting", [unescape(x) for x in lines]


def relay_search(request):
    """Return every earlier matching assistant passage in the named windows. Never choose an author."""
    fields(request, ("via", "sources"))
    via, windows = request["via"], request["sources"]
    require(isinstance(windows, list) and windows, "select one or more bounded source windows")
    lines = role_piece(via, ("user", "paste")).splitlines()
    forms = list(relay_forms(lines, via["log"]["service"]))
    hits, seen = [], set()
    for window in windows:
        fields(window, ("path", "first", "last"))
        scan = locate(window)
        for item in scan["events"]:
            a = item["address"]
            if a["role"] != "assistant":
                continue
            ref = dict(log=scan["log"], address=a)
            if a["thread"] == via["address"]["thread"]:
                if a["at"] >= via["address"]["at"] or stamp(a["time"]) > stamp(via["address"]["time"]):
                    continue
            elif stamp(a["time"]) >= stamp(via["address"]["time"]):
                continue
            body = fetch_event(scan["log"], a, "assistant").splitlines()
            for start in range(len(body) - len(lines) + 1):
                for label, option in forms:
                    if body[start] != option[0] or body[start:start+len(lines)] != option:
                        continue
                    tag = (a["thread"], a["id"], a["sha256"], start)
                    if tag not in seen:
                        seen.add(tag)
                        ref_with_lines = dict(ref, lines=f"{start + 1}-{start + len(lines)}")
                        hits.append(dict(draft=ref_with_lines, match=label, line=item["line"]))
                    break
    hits.sort(key=lambda x: stamp(x["draft"]["address"]["time"]))
    return dict(candidates=hits, lines=len(lines))


def role_id(ref):
    a = ref["address"]
    return (a["thread"], a["id"])


def separate_reply(via, reply, forwarded):
    """An explicit reply to a relay can also be an extra, non-overlapping line of the same turn."""
    answer = role_piece(reply, ("user",))
    require(isinstance(answer, str), "a form needs its question")
    if role_id(reply) != role_id(via):
        require(role_id(reply) not in forwarded, "a relay is not an adoption")
        precedes(via["address"], reply["address"])
        return
    require(via["address"] == reply["address"] and via["log"] == reply["log"],
            "a pasted block cannot double as the reply")
    def bounds(ref):
        spec = ref.get("lines", "*")
        require(re.fullmatch(r"[1-9][0-9]*(?:-[1-9][0-9]*)?", spec), "select separate relay and reply lines")
        a, *b = map(int, spec.split("-"))
        return a, b[0] if b else a
    first, last = bounds(reply)
    for ref in forwarded[role_id(reply)]:
        start, end = bounds(ref)
        require(last < start or end < first, "the reply overlaps forwarded text")


def role_part(part, forwarded, pin):
    fields(part, ("part", "proposal", "relays", "adoption"), ("rule_span",))
    text_field(part["part"])
    proposal, chain, vote = part["proposal"], part["relays"], part["adoption"]
    require(isinstance(chain, list) and (proposal is not None or chain or vote is not None), "empty role account")
    result = dict(proposer=None, relays=[], adopter=None, reach=None)
    last, question = proposal, None
    if proposal is not None:
        question = role_piece(proposal, ("assistant", "user", "call"))
        require(role_id(proposal) not in forwarded, "a forwarded message cannot establish original authorship")
        result["proposer"] = ("user" if proposal["address"]["role"] == "user" else proposal["log"]["service"])
    for leg in chain:
        fields(leg, ("draft", "via"))
        draft, via = leg["draft"], leg["via"]
        body = role_piece(via, ("user", "paste"))
        step = dict(sender="user", receiver=via["log"]["service"], writer=None, match=None)
        if draft is not None:
            text = role_piece(draft, ("assistant",))
            if last is not None and role_id(last) != role_id(draft):
                role_order(last, draft)
            role_order(draft, via)
            step.update(writer=draft["log"]["service"], match=relay_match(text, body, via["log"]["service"]),
                        lines=len(text.splitlines()))
        elif last is not None:
            role_order(last, via)
        result["relays"].append(step)
        last = via
    if vote is not None:
        fields(vote, ("mode", "reach"), ("reply", "target", "event"))
        mode, reach = vote["mode"], vote["reach"]
        require(reach in ("part", "bundle", "implementation", "exception"), "state the scope of adoption")
        if mode == "session":
            fields(vote, ("mode", "reach", "event"))
            require(reach == "part" and text_field(vote["event"]) == pin["adopting_event"] and pin["verdict"] == "session",
                    "no matching explicit session verdict")
            return dict(result, adopter="session", reach=reach, mode=mode)
        if mode == "relay-reply":
            fields(vote, ("mode", "reach", "reply"))
            require(chain, "no relay to answer")
            separate_reply(chain[-1]["via"], vote["reply"], forwarded)
        elif mode == "direct":
            fields(vote, ("mode", "reach"))
            require(not chain and result["proposer"] == "user" and reach == "part",
                    "direct adoption requires a user-originated instruction")
        else:
            fields(vote, ("mode", "reach", "reply"), ("target",))
            reply = vote["reply"]
            answer = role_piece(reply, ("user",))
            require(role_id(reply) not in forwarded, "a relay is not an adoption")
            target = vote.get("target", proposal)
            require(target is not None, "adoption needs a specific target")
            if "target" in vote:
                question = role_piece(target, ("assistant", "call"))
            if last is not None and role_id(last) != role_id(target):
                role_order(last, reply)
            if proposal is not None and role_id(target) != role_id(proposal):
                role_order(proposal, target)
            precedes(target["address"], reply["address"])
            if mode == "form":
                require(isinstance(answer, dict) and target["address"]["role"] == "call"
                        and unique_json(answer["id"]) == ["request_user_input_async", target["address"]["id"], target["item"]]
                        and question == answer["question"], "form did not answer the selected question")
            else:
                require(mode == "reply" and isinstance(answer, str) and target["address"]["role"] == "assistant",
                        "a reply must reference an assistant proposal")
        result.update(adopter="user", reach=reach, mode=mode)
    return result


def role_sources(entries, pins, prior=()):
    forwarded = {}
    for ref in prior:
        forwarded.setdefault(role_id(ref), []).append(ref)
    for parts in entries.values():
        require(isinstance(parts, list) and parts, "need at least one part")
        for p in parts:
            fields(p, ("part", "proposal", "relays", "adoption"), ("rule_span",))
            require(isinstance(p["relays"], list), "expected a relay list")
            for step in p["relays"]:
                via = step["via"]
                forwarded.setdefault(role_id(via), []).append(via)
        require(len(set(text_field(p["part"]) for p in parts)) == len(parts), "duplicate part label")
    return {key: [role_part(p, forwarded, pins[key]) for p in parts] for key, parts in entries.items()}


def previous_relays(b):
    for rec in b["history"]:
        if "roles" in rec["action"]:
            entries = b["role_plans"][rec["action"]["roles"]]["plan"]["entries"]
            for parts in entries.values():
                for part in parts:
                    for step in part["relays"]:
                        yield step["via"]


def role_plan(b, entries, root=None):
    require(isinstance(entries, dict) and entries, "missing roles")
    pins = {u: role_pin(b, u) for u in entries}
    findings = role_sources(entries, pins, previous_relays(b))
    check_role_spans(root, b, entries)
    epoch = b["epochs"][-1]
    plan = dict(project=b["project"], generation=epoch["generation"], entries=entries,
                pins=pins, findings=findings, offset=Path(epoch["source"]).stat().st_size)
    token = fingerprint(plan)
    b.setdefault("role_plans", {})[token] = {"plan": plan}
    return dict(plan=token, pins=pins, findings=findings, authority_changes=0)


def apply_roles(b, receipt):
    action = receipt["action"]
    fields(action, ("op", "event", "project", "roles"))
    token = text_field(action["roles"])
    record = b.get("role_plans", {}).get(token)
    require(record, "unknown role plan")
    plan = record["plan"]
    require(fingerprint(plan) == token and plan["project"] == b["project"] and plan["entries"]
            and plan["generation"] == receipt["generation"] and plan["offset"] <= receipt["at"]
            and plan["pins"] == {u: role_pin(b, u) for u in plan["entries"]}, "premature, stale or invalid role plan")
    for unit in plan["entries"]:
        b.setdefault("roles", {})[unit] = action["event"]
    return sorted(plan["entries"])


def role_summary(b, event=None):
    snapshots = {h["action"]["event"]: b["role_plans"][h["action"]["roles"]]["plan"]
                 for h in b["history"] if "roles" in h["action"]}
    if event is not None:
        require(event in snapshots, "unknown role event")
        plan = snapshots[event]
        findings = role_sources(plan["entries"], plan["pins"])
        require(findings == plan["findings"], "role evidence differs from snapshot")
        return dict(event=event, matched=True, plan=plan)
    return {unit: dict(event=name, findings=snapshots[name]["findings"][unit],
                       head_unchanged=role_pin(b, unit)["head"] == snapshots[name]["pins"][unit]["head"])
            for unit, name in sorted(b.get("roles", {}).items())}


def inheritance_plan(root, b, request):
    """Pin an external, complete decision-file inventory before selecting any active rows."""
    fields(request, ("baseline", "include"))
    allowed = request["include"]
    require(request["baseline"] == b["legacy"], "external inventory differs from the bound baseline")
    require(isinstance(allowed, list) and allowed and all(isinstance(k, str) for k in allowed)
            and len(set(allowed)) == len(allowed), "select distinct baseline decision IDs")
    entries = {}
    for key in sorted(allowed):
        require(key not in b.get("inheritance", {}), "already inherited")
        entries[key] = pinned_units(root, b, key)
    generation = b["epochs"][-1]["generation"]
    plan = {"project": b["project"], "generation": generation, "inventory": fingerprint(b["legacy"]),
            "entries": entries, "scope": "existing-use-only"}
    token = fingerprint(plan)
    b.setdefault("plans", {}).setdefault(token, {"plan": plan,
        "offset": Path(b["epochs"][-1]["source"]).stat().st_size})
    return {"plan": token, "decisions": len(entries), "rules": sum(len(v["units"]) for v in entries.values()),
            "scope": plan["scope"], "entries": entries}


def pinned_units(root, b, key):
    path = FOLDER + "/" + key + ".md"
    require(path in b["legacy"], "not a baseline decision in the active folder")
    raw = path_guard(root, root / path).read_bytes()
    require(digest(raw) == b["legacy"][path], "pinned decision changed")
    meta, _ = parse(raw.decode("utf-8-sig"))
    require(meta["id"] == key and meta["status"] == "accepted" and not meta.get("enforced-by")
            and isinstance(meta["rule"], list) and meta["rule"], "need active textual rules")
    return {"file": b["legacy"][path], "units": [digest(x.encode()) for x in meta["rule"]]}


def inherited_changes(b, receipt):
    """An inheritance receipt confers continuity only. Each later ruling targets one numbered rule."""
    action = receipt["action"]
    event = action["event"]
    if "inherit" not in action and "authority" not in action:
        return []
    rows = b.setdefault("inheritance", {})
    if "inherit" in action:
        fields(action, ("op", "event", "project", "inherit"), ("note",))
        token = text_field(action["inherit"])
        frozen = b.get("plans", {}).get(token)
        require(frozen and receipt["at"] >= frozen["offset"], "missing or premature inheritance plan")
        plan = frozen["plan"]
        require(token == fingerprint(plan) and plan["project"] == b["project"]
                and plan["generation"] == receipt["generation"] and plan["scope"] == "existing-use-only"
                and plan["inventory"] == fingerprint(b["legacy"]) and plan["entries"],
                "wrong project, generation or inheritance inventory")
        for key, info in plan["entries"].items():
            require(key not in rows and b["legacy"].get(FOLDER + "/" + key + ".md") == info["file"]
                    and info["units"], "invalid or repeated inheritance")
            rows[key] = [{"hash": h, "origin": event, "head": event, "verdict": "inherited",
                          "state": "active"} for h in info["units"]]
        return sorted(plan["entries"])

    votes = action["authority"]
    require(isinstance(votes, dict) and votes, "missing authority changes")
    for unit, spec in votes.items():
        fields(spec, ("previous", "verdict"), ("evidence",))
        key, _, number = unit.rpartition("#")
        require(key in rows and re.fullmatch(r"[1-9][0-9]*", number) and int(number) <= len(rows[key]),
                "unknown inherited rule")
        row = rows[key][int(number)-1]
        require(row["head"] == spec["previous"] and row["state"] != "retired", "stale or retired rule")
        verdict = spec["verdict"]
        if verdict in ("operator", "session", "inherited"):
            if "evidence" in spec:
                require(verdict != "inherited", "inherited only is not an attestation")
                packet_refs(b, [spec])
            row.pop("evidence", None)
            if "evidence" in spec:
                row["evidence"] = spec["evidence"]
            row["verdict"] = verdict
        else:
            require("evidence" not in spec, "status does not change authority")
            require(verdict == "retire" or (verdict == "hold" and row["state"] == "active")
                    or (verdict == "restore" and row["state"] == "held"), "invalid inheritance transition")
            row["state"] = {"hold": "held", "restore": "active", "retire": "retired"}[verdict]
        row["head"] = event
    return sorted(votes)


# Historical support for a particular inherited text. It never substitutes for a vote.
BASIS = {
    "matched": ("matched", "내용 확인"),
    "scoped": ("limited scope", "해당 범위 한정"),
    "partial": ("partial", "일부 확인"),
    "documented": ("documented, approval unconfirmed", "문서 확인·승인 근거 미확인"),
    "relayed": ("relayed, approval unconfirmed", "전달 확인·승인 근거 미확인"),
    "unconfirmed": ("unconfirmed", "승인 근거 미확인"),
}


def basis_pins(b, entries):
    require(isinstance(entries, dict) and entries, "missing historical findings")
    pins = {}
    for unit, entry in entries.items():
        fields(entry, ("sha256", "finding", "audit_sha256"))
        require("#" in unit and text_field(entry["finding"]) in BASIS
                and re.fullmatch("[a-f0-9]{64}", text_field(entry["audit_sha256"])), "invalid historical finding")
        pin = role_pin(b, unit)
        require(pin["sha256"] == entry["sha256"] and pin["verdict"] == "inherited",
                "not the inherited rule reviewed")
        pins[unit] = dict(pin, prior=b.get("basis", {}).get(unit, {}).get("event"))
    return pins


def basis_plan(b, entries):
    epoch = b["epochs"][-1]
    plan = dict(project=b["project"], generation=epoch["generation"], entries=entries,
                pins=basis_pins(b, entries), offset=Path(epoch["source"]).stat().st_size)
    token = fingerprint(plan)
    b.setdefault("basis_plans", {})[token] = plan
    return dict(plan=token, findings=len(entries), authority_changes=0)


def apply_basis(b, receipt):
    a = receipt["action"]
    fields(a, ("op", "event", "project", "basis"))
    token = text_field(a["basis"])
    plan = b.get("basis_plans", {}).get(token)
    require(plan and fingerprint(plan) == token and plan["project"] == b["project"]
            and plan["generation"] == receipt["generation"] and plan["offset"] <= receipt["at"]
            and plan["pins"] == basis_pins(b, plan["entries"]), "missing or stale historical review")
    for unit, entry in plan["entries"].items():
        b.setdefault("basis", {})[unit] = dict(entry, event=a["event"])
    return sorted(plan["entries"])


def basis_info(rec):
    f = rec["finding"]
    support = "unconfirmed" if f in ("documented", "relayed") else f
    return dict(finding=f, approval_evidence=support, review=rec["event"])


def basis_footer(d, config):
    """Annotate active inherited rows without exposing private audit locators."""
    if config.get("_compact_basis"):
        return ""
    marks = config.get("_basis", {})
    rows = config.get("_inheritance", {}).get(d.id, [])
    visible = [(i, marks.get(f"{d.id}#{i}")) for i, r in enumerate(rows, 1)
               if r["state"] == "active" and r["verdict"] == "inherited"]
    if not any(v for _, v in visible):
        return ""
    ko = config.get("language") == "ko"
    groups = {}
    for i, entry in visible:
        if entry:
            groups.setdefault(BASIS[entry["finding"]][int(ko)], []).append(f"#{i}")
    title = "과거 승인 근거" if ko else "Past approval evidence"
    if len(groups) == 1 and len(next(iter(groups.values()))) == len(rows):
        return "<br>" + title + " · " + next(iter(groups))
    return "<br>" + title + " · " + " / ".join(", ".join(ids) + " " + label for label, ids in groups.items())


def inheritance_summary(b):
    return {k: [{"unit": k + "#" + str(i), "authority": x["verdict"], "state": x["state"],
                "origin": x["origin"], "event": x["head"], "sha256": x["hash"],
                "evidence": x.get("evidence"),
                **({"history_basis": basis_info(rec)} if (rec := b.get("basis", {}).get(f"{k}#{i}")) else {})}
                for i, x in enumerate(v, 1)]
            for k, v in sorted(b.get("inheritance", {}).items())}


def attach_inheritance(root, b, config):
    inherited = b.get("inheritance", {})
    for key, units in inherited.items():
        require([r["hash"] for r in units] == pinned_units(root, b, key)["units"],
                "inheritance and original rules differ")
    config["_inheritance"] = inherited
    config["_basis"] = b.get("basis", {})


def authority_label(rec, ko):
    if rec["verdict"] == "inherited":
        return "승계" if ko else "Inherited"
    cfg = {"language": "ko" if ko else "en"}
    label = describe(rec["verdict"], cfg)
    if rec["verdict"] == "operator" or rec.get("evidence"):
        label += source_note(rec if rec.get("evidence") else {"unavailable": True}, cfg)
    return label


def basis_intro(ko, area, config):
    lines = authority_intro(ko, area)
    if config.get("_basis") and config.get("_compact_basis"):
        lines[-1] = ("> 승계 범위 유지. 과거 승인 근거는 handoff 참조. 미확인은 보류가 아니다." if ko else
                     "> Keep inherited scope. See handoff for past approvals. Unconfirmed is not held.")
    elif config.get("_basis"):
        lines[-1] = ("> 승계는 기존 범위에서 유효하다. 과거 승인 근거는 별도다. 미확인은 보류가 아니다." if ko else
                     "> Inherited rules retain their scope. Historical findings grant no authority. Unconfirmed does not mean held.")
    return lines


def authority_intro(ko, area):
    prefix = "../" if area else ""
    if ko:
        return [f"> 자동 생성 파일이다. 직접 고치지 않는다. [변경 방법]({prefix}README.md)",
                "> [현재 규칙](../CURRENT.md)과 함께 적용한다." if area else
                "> 이 규칙과 참조 문서는 유효하다. 이유 확인과 변경 제안에만 결정 파일을 연다.",
                "> 승계는 기존 범위에 한한다. 과거 승인 미확인. 새 권한과 제한을 부여하지 않는다."]
    return [f"> This file is generated. Do not edit. [Changes]({prefix}README.md)",
            "> Apply with [CURRENT](../CURRENT.md)." if area else
            "> These rules and their references apply. Read decisions only for reasons or proposed changes.",
            "> Inherited. Keep existing scope. No new rights or limits. Past approval unverified."]


def displayed_rules(d, config):
    original = d.get("rule")
    rows = config.get("_inheritance", {}).get(d.id)
    if rows is None:
        return original, ""
    require([digest(s.encode()) for s in original] == [r["hash"] for r in rows], "wrong inherited text")
    ko = config.get("language") == "ko"
    visible = [(n, r) for n, r in enumerate(rows, 1) if r["state"] == "active"]
    if len(visible) == len(rows) and all(r["verdict"] == "inherited" for r in rows):
        return original, authority_label(rows[0], ko)
    return [f"[#{n} · {authority_label(r, ko)}] " + original[n-1] for n, r in visible], ""


def state_transitions(b, config, rec):
    """A target names its last action, so a stale hold cannot silently follow a replacement."""
    action, touched = rec["action"], set()
    event = action["event"]
    rows = b["rows"]
    def target(key, previous):
        require(key in rows and key not in touched, "missing or repeated target")
        row = rows[key]
        require(previous == last_action(row), "stale target version")
        require(state_of(row) in ("active", "held"), "target is no longer eligible")
        touched.add(key)
        row["head"] = event
        return row

    for kind in ("hold", "restore", "retire", "replace", "correct"):
        group = action.get(kind, {})
        require(isinstance(group, dict), "a transition maps item IDs to versions")
        for key, spec in group.items():
            if kind in ("hold", "restore", "retire"):
                row = target(key, spec)
                if kind == "retire":
                    row["retired"] = event
                    row.pop("held", None)
                elif kind == "hold":
                    require(not row.get("held"), "already held")
                    row["held"] = event
                else:
                    require(row.get("held"), "item is not held")
                    del row["held"]
                continue

            fields(spec, ("item", "verdict", "previous"), ("restore_from",))
            row = target(key, spec["previous"])
            item = valid_item(spec["item"], config)
            packet_refs(b, [item])
            new, verdict = item["id"], spec["verdict"]
            reserve(b, new)
            require(new not in b["queue"] and new not in touched and verdict in ("operator", "session"),
                    "replacement needs a fresh ID and a settled verdict")
            require(new.rsplit("_", 2)[0] == key.rsplit("_", 2)[0], "replacement must keep the topic")
            successor = dict(item=item, verdict=verdict, event=event, previous=key, change=kind)
            if "restore_from" in spec:
                source = spec["restore_from"]
                prior = row.get("previous")
                while prior and prior != source:
                    prior = rows[prior].get("previous")
                require(kind == "replace" and prior and item == dict(rows[prior]["item"], id=new),
                        "restore_from must reproduce a predecessor under a fresh ID")
                successor["restore_from"] = source
            if row.get("held"):
                successor["held"] = event
            row["next"] = new
            rows[new] = successor
            touched.add(new)
    return sorted(touched)


def lineage(b, key):
    require(key in b["rows"], "unknown reviewed item")
    rows, seen = b["rows"], set()
    while rows[key].get("previous"):
        require(key not in seen, "cycle in history")
        seen.add(key)
        key = rows[key]["previous"]
    chain = []
    while key:
        require(key not in chain, "cycle in history")
        chain.append(key)
        key = rows[key].get("next")
    steps = []
    for rec in b["history"]:
        a = rec["action"]
        if a["op"] != "decide":
            continue
        for op in ("votes", "direct", "correct", "replace", "hold", "restore", "retire"):
            for target, value in a.get(op, {}).items():
                if target not in chain:
                    continue
                step = dict(kind=op, item=target, event=a["event"], generation=rec["generation"],
                            at=rec["timestamp"])
                if op in ("replace", "correct"):
                    step["to"] = value["item"]["id"]
                    if value.get("restore_from"):
                        step["restore_from"] = value["restore_from"]
                if "note" in a:
                    step["note"] = a["note"]
                steps.append(step)
    return {"members": [{"id": k, "state": state_of(rows[k]), "event": last_action(rows[k]),
                         "origin": rows[k]["verdict"]} for k in chain], "steps": steps}


def source_ready(e):
    try:
        log = Path(e["source"])
        info = log.stat()
        return ([info.st_dev, info.st_ino] == e["inode"] and info.st_size >= e["cursor"]
                and identify(log) == e["thread"])
    except (OSError, KeyError, TypeError, ValueError):
        return False


# A role link addresses a part of a specific, reviewed plan. Authority still belongs to the rule.
def role_rule(root, b, unit):
    key, sep, number = unit.rpartition("#")
    if not sep:
        row = b["rows"][unit]
        return row["item"]["rule"], state_of(row)
    row = b["inheritance"][key][int(number)-1]
    path = FOLDER + "/" + key + ".md"
    raw = path_guard(root, root / path).read_bytes()
    require(digest(raw) == b["legacy"][path], "changed rule source")
    meta, _ = parse(raw.decode("utf-8-sig"))
    text = meta["rule"][int(number)-1]
    require(meta["id"] == key and digest(text.encode()) == row["hash"], "rule position changed")
    return text, row["state"]


def check_role_spans(root, b, entries):
    for unit, parts in entries.items():
        spans = [p["rule_span"] for p in parts if "rule_span" in p]
        if not spans:
            continue
        require(root is not None, "rule selection needs a bound project")
        text, _ = role_rule(root, b, unit)
        for pair in spans:
            require(isinstance(pair, list) and len(pair) == 2 and all(type(i) is int for i in pair)
                    and 0 <= pair[0] < pair[1] <= len(text) and text[pair[0]:pair[1]].strip(),
                    "select a nonempty interval in the pinned rule")
        # Overlapping descriptions can have different scopes. Never infer order from punctuation.
        require(len(set(map(tuple, spans))) == len(spans), "identical intervals need separate evidence lookup")


def role_link(token, unit, index):
    return fingerprint(["role-part-v1", token, unit, index])


def join_private_parts(b, views, *, legacy=False):
    """Add a name to its own finding. Never align a delivered list by its position."""
    receipts = {h["action"]["event"]: h["action"]["roles"] for h in b["history"] if "roles" in h["action"]}
    for unit, view in views.items():
        event = b["roles"][unit]
        require(view["event"] == event, "stale role event")
        token = receipts[event]
        plan = b["role_plans"][token]["plan"]
        labels = {role_link(token, unit, i): p["part"] for i, p in enumerate(plan["entries"][unit])}
        rows = view["findings"]
        if legacy:
            # Keep the original parallel lists for older local readers. Copy before enriching.
            view.update(parts=list(labels.values()), refs=list(labels))
            if len(labels) > 1:
                require(rows == plan["findings"][unit] and len(rows) == len(labels), "incomplete role plan")
                rows = [dict(row, ref=ref) for row, ref in zip(rows, labels)]
        if len(labels) > 1:
            require(len(rows) == len(labels) and {f["ref"] for f in rows} == labels.keys(),
                    "missing or duplicated part reference")
            view["findings"] = [dict(f, part=labels[f["ref"]]) for f in rows]


def private_handoff(root, b):
    """Local, owner-only view. The default handoff and individual lookups stay separate."""
    folder = private_folder(root)
    for path in (folder, folder / "book.json"):
        info = path_guard(root.parent, path).stat()
        require(info.st_uid == os.geteuid() and not info.st_mode & 0o077,
                "private handoff requires an owner-only review folder and book")
    view = handoff_summary(root, b)
    view["visibility"] = "private"
    if "roles" in view:
        join_private_parts(b, view["roles"])
        ko = load_config(root).get("language") == "ko"
        view["guide"]["lookup"] = (
            "복수 판정의 part는 비공개 항목명이다. 같은 판정의 ref로만 연결한다. 현재 효력은 state를 따른다."
            if ko else "For multiple findings, part is private. Use the ref on that finding, never list order. "
            "State determines current effect.")
    return view


def visible_role_text(text, part, state, guides, labels):
    if state != "active" or "rule_span" not in part or not any(text in page for page in guides):
        return None
    start, end = part["rule_span"]
    passage = text[start:end]
    normalized = normalized_label(passage)
    if any(name in normalized for name in labels):
        return None
    return passage


def normalized_label(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def active_hold(b, unit):
    if unit in b["rows"]:
        return b["rows"][unit]["held"]
    for rec in reversed(b["history"]):
        action = rec["action"]
        if action.get("authority", {}).get(unit, {}).get("verdict") == "hold":
            return action["event"]
    raise ValueError("no hold record for held rule")


def role_context(root, b):
    """Keep the rollout and private names out of the handoff, even if the array is reordered."""
    receipts = {h["action"]["event"]: h["action"]["roles"] for h in b["history"] if "roles" in h["action"]}
    labels = {normalized_label(p["part"]) for token in receipts.values()
              for parts in b["role_plans"][token]["plan"]["entries"].values() for p in parts}
    guides = []
    for name, expected in projected_pages(root, b).items():
        raw = path_guard(root, root / name).read_bytes()
        require(digest(raw) == expected, "changed generated page")
        guides.append(raw.decode("utf-8"))
    result = {}
    for unit, event in sorted(b.get("roles", {}).items()):
        token = receipts[event]
        plan = b["role_plans"][token]["plan"]
        text, state = role_rule(root, b, unit)
        pin = role_pin(b, unit)
        old = plan["pins"][unit]
        require(old["sha256"] == pin["sha256"], "different rule under a role finding")
        parts, findings = plan["entries"][unit], plan["findings"][unit]
        require(len(parts) == len(findings), "missing role part")
        visible = []
        for i, (part, finding) in enumerate(zip(parts, findings)):
            # A private label is never a fallback caption, even for a single part.
            excerpt = visible_role_text(text, part, state, guides, labels)
            item = {k: finding[k] for k in ("proposer", "adopter", "reach", "mode") if k in finding}
            item["relays"] = [{k: leg[k] for k in ("writer", "sender", "receiver", "match", "lines") if k in leg}
                              for leg in finding["relays"]]
            item.update(ref=role_link(token, unit, i), rule_excerpt=excerpt,
                        adoption="recorded" if finding["adopter"] else "unconfirmed")
            if excerpt is not None:
                item["rule_span"] = part["rule_span"]
            visible.append(item)
        result[unit] = dict(event=event, head_unchanged=pin["head"] == old["head"], state=state,
                            authority=pin["verdict"], head_event=pin["head"], findings=visible)
        if state == "held":
            result[unit]["hold_event"] = active_hold(b, unit)
    return result


def role_addresses(part):
    """Expose only the selected row locators. No local paths, part labels, messages or sibling plans."""
    def address_only(ref):
        if ref is None:
            return None
        a = ref["address"]
        record = dict(service=ref["log"]["service"], role=a["role"], time=a["time"], at=a["at"], sha256=a["sha256"])
        if "item" in ref:
            record["question"] = ref["item"]
        elif "questions" not in ref:
            record["lines"] = ref.get("lines", "*")
        return record
    out = dict(proposal=address_only(part["proposal"]), relays=[
        dict(draft=address_only(leg["draft"]), via=address_only(leg["via"])) for leg in part["relays"]])
    vote = part["adoption"]
    if vote is not None:
        if vote["mode"] == "session":
            out["session_event"] = vote["event"]
        elif vote["mode"] == "direct":
            out["reply"] = out["proposal"]
        else:
            target = part["relays"][-1]["via"] if vote["mode"] == "relay-reply" else vote.get("target", part["proposal"])
            out.update(target=address_only(target), reply=address_only(vote["reply"]))
            if vote["mode"] == "form":
                out["reply"]["questions"] = [target["item"]]
    return out


def inspect_role(root, b, ref):
    """Resolve exactly one current reference and check only its original rows."""
    require(re.fullmatch(r"[a-f0-9]{64}", ref), "invalid part reference")
    matches = [(unit, view, i, f) for unit, view in role_context(root, b).items()
               for i, f in enumerate(view["findings"]) if f["ref"] == ref]
    require(len(matches) == 1, "unknown or superseded part reference; refresh handoff")
    unit, view, i, finding = matches[0]
    token = next(h["action"]["roles"] for h in b["history"] if h["action"]["event"] == view["event"])
    plan = b["role_plans"][token]["plan"]
    part = plan["entries"][unit][i]
    try:
        forwarded = {}
        stop = next(i for i, h in enumerate(b["history"]) if h["action"]["event"] == view["event"])
        for via in previous_relays(dict(b, history=b["history"][:stop+1])):
            forwarded.setdefault(role_id(via), []).append(via)
        same = role_part(part, forwarded, plan["pins"][unit]) == plan["findings"][unit][i]
        if finding.get("mode") == "session":
            same = same and receipt_check(b, part["adoption"]["event"])["verified"]
    except (OSError, ValueError, TypeError, KeyError, IndexError, OverflowError):
        same = False
    del view["findings"]
    return dict(view, unit=unit, finding=finding, evidence=role_addresses(part),
                source_status="matched" if same else "unavailable-or-changed")


def handoff_guide(ko):
    if ko:
        return dict(state="held는 명시적 보류다. unknown은 결정 미확정이다. 기존 규칙의 효력은 state를 따른다.",
                    adoption="unconfirmed는 과거 채택 근거 미확인이다. 이 표시로 보류하거나 새로 허가하지 않는다.",
                    reach="bundle은 해당 묶음, implementation은 당시 구현, exception은 한정 예외에만 해당한다.",
                    lookup="rule_excerpt가 없으면 순서로 추측하지 않는다. roles --part REF의 matched는 원본 대조 결과다.")
    return dict(state="Only held means an explicit hold. Unknown decisions need clarification. Read the current rule state.",
                adoption="Unconfirmed means adoption evidence is missing. It grants no permission and imposes no hold.",
                reach="Bundle covers the named proposal, implementation only that work, exception only its stated scope.",
                lookup="Never infer a missing rule_excerpt from order. A match via roles --part REF verifies only the selected sources.")


def handoff_summary(root, b):
    """Compact handoff. Only selected guide text, never private labels or conversation excerpts."""
    e = b["epochs"][-1]
    report = dict(generation=e["generation"], start=e["start"], cursor=e["cursor"],
                  available=source_ready(e), pending=bool(b.get("pending")),
                  last_completed=b.get("completed"), waiting=[],
                  pages=[], active=[], held=[], retired=[], unresolved=[])
    if b.get("moves") or "departed" in b:
        report["restored_read_only"] = read_only(b)
        if read_only(b):
            report["available"] = False
    if len(b["epochs"]) > 1:
        prior = b["epochs"][-2]
        report["predecessor"] = {"generation": prior["generation"], "stop": prior["cursor"]}
    if "completed" not in b and not b.get("pending"):
        report["last_completed"] = b["history"][-1]["action"]["event"]
    if b.get("pending"):
        if "transaction" not in b:
            report["resume"] = "use the original tool to finish the prior version"
        else:
            report["resume"] = "build"
            report["reason"] = b["transaction"]["reason"]
            report["paths"] = b["transaction"]["changed"]
        report["interrupted"] = b["history"][-1]["action"]["event"]
    else:
        check_projection(root, b)
        report["pages"] = sorted(k for k in projected_pages(root, b) if k != VIEW)
        if b.get("inheritance"):
            report["inheritance"] = inheritance_summary(b)
        report["guide"] = handoff_guide(load_config(root).get("language") == "ko")
        if b.get("basis"):
            report["guide"]["history_basis"] = (
                "과거 승인 근거는 원래 범위에 한한다. 일부 확인은 나머지가 미확인이라는 뜻이다. 효력은 state를 따른다."
                if load_config(root).get("language") == "ko" else
                "Historical evidence covers only the recorded scope. Partial leaves the remainder unconfirmed. "
                "An evidence finding never changes current authority or state.")
        if b.get("roles"):
            report["roles"] = role_context(root, b)
        for k, row in sorted(b["rows"].items()):
            status = state_of(row)
            if status in ("active", "held"):
                report[status].append(dict(id=k, event=last_action(row), evidence=row["item"].get("evidence")))
            elif status == "retired":
                report["retired"].append(k)
            elif status in ("propose", "unknown"):
                report["unresolved"].append({"id": k, "state": status})
    for k, rev in b["queue"].items():
        report["waiting"].append({"id": k, "revision": rev, "evidence": b["drafts"][rev].get("evidence")})
    return report


def inventory(root):
    """Report only what survives in the checkout. Do not create a replacement trust book."""
    visible, unreadable = {}, []
    for f in record_files(root):
        try:
            m, _ = parse(read(path_guard(root, f)))
            visible[str(f.relative_to(root))] = m["status"]
        except (KeyError, TypeError, OSError, ValueError, yaml.YAMLError):
            unreadable.append(str(f.relative_to(root)))
    return {"verified": False, "local_files": visible, "unreadable": unreadable,
            "not_established": ["session", "authority", "history", "private evidence", "drafts", "pending writes"]}



def replay_rows(b, config):
    """Fold private receipts in source order. The current transcript is never needed for replay."""
    rows = {}
    scratch = dict(b, rows=rows, queue={}, inheritance={}, roles={}, basis={})
    epochs = b["epochs"]
    g, pos = 1, 0
    calls, events = set(), set()
    require(b["history"] and epochs, "empty review history")
    placements = moves_by_position(b)
    for index, rec in enumerate(b["history"]):
        if index in placements:
            require(g < len(epochs) and epochs[g-1]["cursor"] == pos, "missing restoration generation")
            transition_check(rec, placements[index], epochs[g-1], epochs[g])
            g += 1
            pos = 0
        epoch_info = epochs[g - 1]
        action = rec["action"]
        name, op = action["event"], action["op"]
        require(rec["generation"] == epoch_info["generation"] == g
                and rec["thread"] == epoch_info["thread"] and action["project"] == b["project"]
                and pos <= rec["at"] < rec["end"] <= epoch_info["cursor"]
                and name not in events and rec["call"] not in calls, "out-of-sequence review receipt")
        calls.add(rec["call"])
        events.add(name)
        if op in ("bind", "handover"):
            grant = rec["grant"]
            require(grant and pos <= grant["at"] < rec["at"], "missing designation link")
            if not index and op == "bind" and "proof" in action:
                verify_appointment(b, rec)
            else:
                require(grant["id"] == action["grant"], "wrong designation link")
        if not index:
            if "initial-appointment" in config:
                require("proof" in action and action.get("choice") == "phrase", "wrong initial appointment method")
            require(op == "bind" and ("proof" in action or action["root"] == b["root"])
                    and rec["end"] == epoch_info["start"], "incorrect start of review")
        elif index in placements:
            pos = rec["end"]
            continue
        elif op == "handover":
            require(epoch_info.get("stop", rec["end"]) == rec["end"] == epoch_info["cursor"]
                    and g < len(epochs) and action["next"] == epochs[g]["thread"] != rec["thread"],
                    "inconsistent succession boundary")
            pos = epochs[g]["start"]
            g += 1
            continue
        else:
            require(op == "decide", "unexpected receipt")
            if action.get("votes"):
                batch = b["batches"][action["batch"]]
                require(fingerprint([b["project"], g, batch["queue"]]) == action["batch"],
                        "snapshot fingerprint mismatch")
                scratch["queue"] = {k: batch["queue"][k] for k in action["votes"]}
            accept_batch(scratch, config, rec)
        pos = rec["end"]
    require(g == len(epochs) and pos == epochs[-1]["cursor"] and "stop" not in epochs[-1],
            "session cursor does not match history")
    for k, rev in b["queue"].items():
        draft = b["drafts"][rev]
        require(k not in rows and draft["id"] == k and rev == fingerprint([b["project"], draft]),
                "inconsistent pending draft")
    require(scratch["basis"] == b.get("basis", {}), "historical findings differ from history")
    require(scratch["roles"] == b.get("roles", {}), "role links differ from history")
    require(scratch["inheritance"] == b.get("inheritance", {}), "inherited authority differs from history")
    return rows


def check_history(b, config):
    expected = replay_rows(b, config)
    # M04 corrections did not store these two derived labels.
    for k, row in b["rows"].items():
        if row.get("previous") and "change" not in row and expected[k].get("change") == "correct":
            row["change"] = "correct"
            b["rows"][row["previous"]].setdefault("head", row["event"])
    require(expected == b["rows"], "cached rulings differ from their history")
    b["rows"] = expected



def accept_batch(b, config, receipt):
    action = receipt["action"]
    if "basis" in action:
        return apply_basis(b, receipt)
    if "roles" in action:
        return apply_roles(b, receipt)
    fields(action, ("op", "event", "project"), ("batch", "votes", "direct", "correct", "note",
                                                "replace", "hold", "restore", "retire", "inherit", "authority"))
    if "note" in action:
        text_field(action["note"])
    changes = inherited_changes(b, receipt) + state_transitions(b, config, receipt)
    votes, direct = action.get("votes", {}), action.get("direct", {})
    require(isinstance(votes, dict) and isinstance(direct, dict)
            and (votes or direct or changes), "empty or invalid ruling")
    require(bool(action.get("batch")) == bool(votes), "select a batch for candidate rulings only")
    touched = []
    if votes:
        batch = b["batches"].get(action["batch"])
        require(batch and batch["generation"] == receipt["generation"] and receipt["at"] >= batch["offset"],
                "unknown, premature or retired batch")
        require(votes.keys() <= batch["queue"].keys(), "item is outside the reviewed snapshot")
        for key in votes:
            rev = batch["queue"][key]
            require(b["queue"].get(key) == rev, "candidate is no longer pending at this revision")
            item = b["drafts"][rev]
            require(item["id"] == key and rev == fingerprint([b["project"], item]), "candidate mismatch")
            touched.append((item, votes[key], None))
            del b["queue"][key]
    for key, spec in direct.items():
        fields(spec, ("item", "verdict"))
        require(key == spec["item"]["id"] and key not in b["queue"], "direct decision ID mismatch or queued")
        touched.append((spec["item"], spec["verdict"], None))
    for item, verdict, prev_key in touched:
        key = valid_item(item, config)["id"]
        packet_refs(b, [item])
        reserve(b, key)
        require(verdict in ("session", "operator", "propose", "reject", "unknown"),
                "choose session, operator, propose, reject or unknown")
        b["rows"][key] = {"item": item, "verdict": verdict, "event": action["event"], "previous": prev_key}
    return changes + [t[0]["id"] for t in touched]


def receipt_check(b, name):
    """Optional inspection. Rulings do not depend on continued log availability."""
    rec = next((z for z in b["history"] if z["action"]["event"] == name), None)
    require(rec, "unknown event")
    path = log_file(b["epochs"][rec["generation"] - 1]["source"])
    require(identify(path) == rec["thread"], "source no longer matches the designated session")
    if agent_parts(rec["thread"])[0] != "Codex":
        grant = rec.get("grant")
        start = grant["at"] if grant else rec["at"]
        original, = list(agent_actions(actor_log(path), path, start, rec["end"], grant["id"] if grant else None))
        require(all(original[k] == rec[k] for k in original), "original action or owner message changed")
        return {"verified": True, "event": name, "time": rec["timestamp"], "generation": rec["generation"],
                "operation": rec["action"]["op"], "native_call_sha256": rec["hash"], "user_designation": bool(grant)}
    with path.open("rb") as f:
        f.seek(rec["at"])
        raw = f.readline()
        require(digest(raw) == rec["hash"] and f.tell() == rec["end"], "original call changed")
        row = json.loads(raw)
        p = row["payload"]
        require(row["type"] == "response_item" and p["call_id"] == rec["call"]
                and (p["type"], p["name"], p["status"]) == ("custom_tool_call", "exec", "completed")
                and p["input"].startswith(MARKER.decode())
                and unique_json(p["input"].split("\n")[0][len(MARKER):]) == rec["action"],
                "native event does not match this record")
        grant = rec.get("grant")
        if grant:
            f.seek(grant["at"])
            user = f.readline()
            payload = json.loads(user)["payload"]
            require(digest(user) == grant["sha256"] and user_evidence(payload) and payload.get("id") == grant["id"],
                    "original designation changed")
    return {"verified": True, "event": name, "time": rec["timestamp"], "generation": rec["generation"],
            "operation": rec["action"]["op"], "native_call_sha256": rec["hash"],
            "user_designation": bool(grant)}


def source_note(item, config):
    if "evidence" in item:
        return " · 비공개 원문 연결" if config.get("language") == "ko" else " · private evidence attached"
    if "unavailable" in item:
        return " · 원문 미확보" if config.get("language") == "ko" else " · original unavailable"
    return ""


def describe(verdict, config):
    if config.get("language") == "ko":
        return {"operator": "사용자 결정 · 신뢰세션 확인 · 사용자 인용 생략", "session": "신뢰세션 결정",
                "reject": "기각", "propose": "제안", "unknown": "미확정"}[verdict]
    return {"operator": "Operator decision attested by trusted session · no quote here",
            "session": "Trusted session decision", "reject": "Rejected", "propose": "Proposal",
            "unknown": "Unsettled"}[verdict]


def project_item(r, config):
    it = r["item"]
    k, v = it["id"], r["verdict"]
    kr = config.get("language") == "ko"
    status = {"operator": "accepted", "session": "accepted", "reject": "rejected",
              "propose": "proposed", "unknown": "proposed"}[v]
    if r.get("next"):
        status = "superseded by " + r["next"]
    elif r.get("retired"):
        status = "deprecated"
    elif r.get("held"):
        status = "suspended"
    meta = {"id": k, "date": day_of(ID.fullmatch(k)[1]), "status": status,
            "decision-makers": config["owner"] if v == "operator" else ("신뢰세션" if kr else "Trusted session"),
            "area": it["area"], "scope": it["scope"], "rule": [it["rule"]]}
    if r.get("previous"):
        meta["supersedes"] = [r["previous"]]
    # Render one independently decided obligation per file. Private evidence stays outside Git.
    lines = ["---"]
    for name, value in meta.items():
        if isinstance(value, list):
            lines.extend([name + ":", *("  - " + canonical(x) for x in value)])
        else:
            lines.append(name + ": " + canonical(value))
    lines.extend(["---", "", "# " + it["title"], "", CONTEXT, "", describe(v, config) + source_note(it, config) + "."])
    if v == "operator":
        lines.append("원문 없음" if kr else "No quote on record")
    if status == "deprecated":
        lines.extend(["", "## 폐기 이유" if kr else "## Why it was dropped", "",
                      "신뢰세션이 종료했어요." if kr else "Retired by the trusted session."])
    if v == "reject":
        lines.extend(["", "## 거절 이유" if kr else "## Why it was rejected", "",
                      "신뢰세션 기각. 별도 설명은 선택 사항이에요." if kr else "Rejected by the trusted session. Rationale optional."])
    raw = "\n".join(lines) + "\n"
    parsed, body = parse(raw)
    issues = field_errors(parsed, body, k, config["areas"], config["owner"], config["extended"], reviewed=True)
    require(not issues and parsed == meta, "invalid projection: " + " | ".join(issues))
    d = Decision(meta, body)
    d.folder = d.home
    return d, raw.encode()


def project_files(root, b, config):
    packet_refs(b, (r["item"] for r in b["rows"].values()))
    docs, output = {}, {}
    for key, r in b["rows"].items():
        d, raw = project_item(r, config)
        require(key == d.id, "decision identity mismatch")
        docs[key] = d
        output[d.home + "/" + key + ".md"] = raw
    for p in b["legacy"]:
        meta, body = parse(read(root / p))
        d = Decision(meta, body, str(Path(p).parent))
        require(d.id not in docs, "duplicate legacy ID")
        docs[d.id] = d
    report = Report()
    archive = archived_ids(root, config, report)
    extra = load_extra(root, config, report)
    config["_rulings"] = b["rows"]
    attach_inheritance(root, b, config)
    pages = {FOLDER + "/" + p: text.encode() for p, text in render(config, docs).items()}
    if b.get("document_index"):
        pages[VIEW] = document_view(b["config"], {**b["legacy"], **checksums(output)}, pages)
    planned = dict.fromkeys(b.get("pages", {}), False)
    planned.update(dict.fromkeys(pages, True))
    check_links(root, docs, archive, report, extra, planned)
    require(not report.errors, " | ".join(report.errors))
    return output, pages


def checksums(files):
    return {p: digest(raw) for p, raw in files.items()}


def sync_directory(folder):
    fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def disk_hash(root, name):
    p = path_guard(root, root / name)
    if not p.exists():
        return None
    require(p.is_file(), "not a managed file: " + str(name))
    return digest(p.read_bytes())


def projected_pages(root, b):
    if "pages" in b:
        return b["pages"]
    # A completed M04 book did not persist page fingerprints.
    return checksums(project_files(root, b, load_config(root))[1])


def page_snapshot(root, keys):
    return {name: h for name in keys if (h := disk_hash(root, name)) is not None}


def layout(root, b):
    pages = projected_pages(root, b)
    return dict(b["applied"]), dict(pages)


def new_transaction(root, b, before, out, pages, reason):
    old, old_pages = before
    files = {**old, **old_pages}
    target = checksums({**out, **pages})
    # An unmanaged file at a new target is never an empty slot.
    observed = verify_paths(root, b)
    require(observed == old, "unreviewed edit before transaction")
    for name in files.keys() | target.keys():
        require(disk_hash(root, name) == files.get(name), "concurrent edit: " + name)
    changes = sorted(k for k in files.keys() | target.keys() if files.get(k) != target.get(k))
    tx = dict(before=files, target=target, changed=changes, reason=reason,
              nonce=os.urandom(12).hex())
    b.update(pending=True, transaction=tx)
    store_book(root, b)


def saved_root(root, tx):
    return path_guard(root.parent, private_folder(root) / "writes" / tx["nonce"])


def unpublish(root, dest, saved, expected):
    """Keep the removed inode in the private journal. A writer with an open handle retains its data."""
    saved.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not saved.exists(), "concurrent restoration; inspect saved files")
    os.rename(dest, saved)
    sync_directory(saved.parent)
    sync_directory(dest.parent)
    if disk_hash(root.parent, saved.relative_to(root.parent)) != expected:
        if not dest.exists() and saved.is_file() and not saved.is_symlink():
            try:
                os.link(saved, dest)
            except FileExistsError:
                pass
        raise ValueError("concurrent write preserved; compare the saved version of " + dest.name)


def prepare_files(root, tx, output):
    folder = saved_root(root, tx)
    for key in tx["changed"]:
        if key in output:
            stage = path_guard(root.parent, folder / "stage" / key)
            if not stage.is_file() or digest(stage.read_bytes()) != tx["target"][key]:
                write_atom(stage, output[key])
            require(digest(stage.read_bytes()) == tx["target"][key], "staging error: " + key)
    return folder


def apply_files(root, b, output, pages):
    tx = b["transaction"]
    raw = {**output, **pages}
    require(checksums(raw) == tx["target"], "cannot reproduce the recorded transaction")
    folder = prepare_files(root, tx, raw)
    before, target = tx["before"], tx["target"]
    known = before.keys() | target.keys()
    require(verify_paths(root, b).keys() <= known, "unexpected record; no overwrite")
    def available(key):
        cur, start, end = disk_hash(root, key), before.get(key), target.get(key)
        saved = path_guard(root.parent, folder / "previous" / key)
        if saved.exists():
            require(disk_hash(root.parent, saved.relative_to(root.parent)) == start,
                    "external edit preserved in journal for " + key)
        if start == end:
            require(cur == start, "concurrent edit preserved: " + key)
        elif cur is None and start is not None:
            require(saved.exists(), "unexpected deletion: " + key)
        else:
            require(cur in (start, end), "concurrent edit preserved: " + key)
        return cur, saved

    # Validate the entire manifest before touching any remaining destination.
    for k in sorted(known):
        available(k)
    # Materialize new records first, then retire old locations, and publish the guide last.
    def order(k):
        return (0 if k in output else 3 if k == FOLDER + "/CURRENT.md" else 2 if k in pages else 1, k)
    for key in sorted(tx["changed"], key=order):
        cur, saved = available(key)
        if cur == target.get(key):
            continue
        dest = path_guard(root, root / key)
        if cur is not None:
            unpublish(root, dest, saved, cur)
        if key in raw:
            stage = path_guard(root.parent, folder / "stage" / key)
            require(digest(stage.read_bytes()) == target[key], "staged file changed")
            write_atom(dest, stage)
        require(available(key)[0] == target.get(key), "concurrent edit preserved: " + key)

    require(verify_paths(root, b) == checksums(output), "concurrent record change")
    for k in known:
        require(available(k)[0] == target.get(k), "concurrent change: " + k)
    b.update(applied=checksums(output), pages=checksums(pages), pending=False,
             completed=b["history"][-1]["action"]["event"])
    del b["transaction"]
    store_book(root, b)
    return {"files": len(output), "pages": len(pages) - int(VIEW in pages), "waiting": len(b["queue"]),
            "changed": len(tx["changed"]), "reason": tx["reason"]}


def project(root, b, config):
    """Resume the saved plan or explicitly reconstruct generated pages and missing managed records."""
    insist(not read_only(b), "read-only restore. No changes can be written")
    current = verify_paths(root, b)
    if not b.get("pending") and not b.get("document_index") and (b["rows"] or b.get("inheritance")):
        # Older books acquire the public comparison file only on an explicit rebuild or a new ruling.
        b.setdefault("pages", projected_pages(root, b))
        b["document_index"] = True
    out, pages = project_files(root, b, config)
    if b.get("pending"):
        require("transaction" in b, "unfinished older book; resume with its original tool")
    else:
        require(all(b["applied"].get(k) == value for k, value in current.items()), "unreviewed edit")
        require(checksums(out) == b["applied"], "review history and file inventory differ")
        page_map = projected_pages(root, b)
        actual = page_snapshot(root, page_map)
        if current == b["applied"] and actual == checksums(pages) == page_map:
            return {"files": len(out), "pages": len(pages) - int(VIEW in pages), "waiting": len(b["queue"]), "changed": 0}
        new_transaction(root, b, (current, actual), out, pages, "rebuild")
    return apply_files(root, b, out, pages)



def trusted_check(root, config):
    b = book_for(root, config)
    if b:
        verified_projection(root, b, config)
    return b


def decide(root, b, config, args):
    replay = next((h for h in b["history"] if h["action"]["event"] == args.event), None)
    if replay:
        require(replay["action"]["op"] == "decide", "not a decision")
        if b.get("pending"):
            require(b["history"][-1] == replay, "another ruling awaits projection")
            project(root, b, config)
        else:
            check_projection(root, b)
        return {"event": args.event, "already_applied": True}
    check_projection(root, b)
    before = layout(root, b)
    b.setdefault("completed", b["history"][-1]["action"]["event"])
    rec = accept_event(b, "decide", args.event)
    touched = accept_batch(b, config, rec)
    check_history(b, config)
    if "roles" in rec["action"]:
        plan = b["role_plans"][rec["action"]["roles"]]["plan"]
        check_role_spans(root, b, plan["entries"])
        require(role_sources(plan["entries"], plan["pins"], previous_relays(b)) == plan["findings"], "source mismatch")
        b["completed"] = args.event
        store_book(root, b)
        return dict(event=args.event, items=touched, changed=0, files=0, authority_changes=0)
    b["document_index"] = True
    out, pages = project_files(root, b, config)
    new_transaction(root, b, before, out, pages, "ruling")
    result = {"event": args.event, "items": touched, **apply_files(root, b, out, pages)}
    if "basis" in rec["action"]:
        result["authority_changes"] = 0
    return result


def review_cmd(root, config, args):
    cmd = args.command
    if cmd == "restore":
        return restore_ledger(root, args)
    if cmd not in ("bind", "handover", "resume", "relink"):
        require(not args.session and not args.grant and not args.project, "cannot change the source of a bound command")
    if cmd == "inventory":
        return inventory(root)
    if cmd == "bind":
        return bind_project(root, args)
    b = book_for(root, config)
    require(b, "this project is not bound")
    insist(not read_only(b) or cmd in READ_ONLY, "read-only restore. No ruling authority is active here")
    token = READ_LINKS.set(b.get("read_links", {}))
    try:
        return ledger_command(root, b, config, args)
    finally:
        READ_LINKS.reset(token)


def ledger_command(root, b, config, args):
    cmd = args.command
    if cmd == "backup":
        return export_ledger(root, b, args)
    if cmd == "recovery-status":
        return recovery_status(root, b)
    if cmd == "relink":
        return relink_source(root, b, args.session)
    if cmd == "resume":
        return resume_ledger(root, b, args)
    if cmd == "relay-search":
        return relay_search(unique_json(sys.stdin.read()))
    if cmd == "roles":
        check_projection(root, b)
        if args.part is not None:
            require(args.event is None, "select a part or an event")
            return inspect_role(root, b, args.part)
        result = role_summary(b, args.event)
        if args.event is None:
            join_private_parts(b, result, legacy=True)
        return result
    if cmd == "inheritance":
        check_projection(root, b)
        attach_inheritance(root, b, config)
        return {"rules": inheritance_summary(b),
                "changes": [{"event": r["action"]["event"], "generation": r["generation"],
                             "action": r["action"]} for r in b["history"]
                            if "inherit" in r["action"] or "authority" in r["action"]]}
    if cmd == "handoff":
        view = private_handoff(root, b) if args.private else handoff_summary(root, b)
        return with_observations(root, view, args.private)
    if cmd == "lineage":
        check_projection(root, b)
        data = unique_json(sys.stdin.read())
        fields(data, ("item",))
        return lineage(b, data["item"])
    if cmd in SOURCE_TOOLS:
        return evidence_cli(root, b, cmd)
    if cmd == "trail":
        if args.event:
            return receipt_check(b, args.event)
        return {"project": b["project"], "generation": len(b["epochs"]), "pending": b.get("pending", False),
                "events": [{"id": r["action"]["event"], "generation": r["generation"],
                            "action": r["action"]["op"], "time": r["timestamp"]} for r in b["history"]],
                "rulings": b["rows"], "waiting": len(b["queue"])}
    if cmd == "pending":
        return {"pending": b.get("pending", False), "items": list(outstanding(b).values())}
    if cmd in ("handover", "decide"):
        require(args.event is not None, "missing --event")
    if cmd == "decide":
        return decide(root, b, config, args)
    check_projection(root, b)
    if cmd == "handover":
        return handover(root, b, args)
    if cmd == "basis-plan":
        result = basis_plan(b, unique_json(sys.stdin.read()))
    elif cmd == "roles-plan":
        result = role_plan(b, unique_json(sys.stdin.read()), root)
    elif cmd == "inherit-plan":
        result = inheritance_plan(root, b, unique_json(sys.stdin.read()))
    elif cmd == "capture":
        entries = unique_json(sys.stdin.read())
        result = {"queued": (rekey_pending(b, config, entries) if isinstance(entries, dict)
                             else capture(b, config, entries))}
    elif cmd == "inbox":
        result = freeze(b)
    else:
        raise ValueError("unknown review command")
    store_book(root, b)
    return result


def trust_entry(args):
    root = args.root.resolve(strict=True)
    config = load_config(root)
    if args.authority:
        require("trust-project" in config, "authority check requires a bound project")
    if args.command not in REVIEW_COMMANDS and not ("trust-project" in config or private_folder(root).exists()):
        return False
    # All writes use the same advisory lock on the project directory, even across a config rename.
    import fcntl
    fd = os.open(root / FOLDER, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        config = load_config(root)
        if args.command == "build":
            b = book_for(root, config)
            require(b, "review state missing")
            result = project(root, b, config)
            print("NOTE   Review projection " + canonical(result))
            print("build: 0 blocked, 0 warnings")
            return True
        if args.command in REVIEW_COMMANDS:
            require(args.id is None, "unexpected argument")
            print(canonical(review_cmd(root, config, args)))
            return True
        if args.command == "check":
            return check(root, args.base, args.exact, authority=args.authority)
        trusted_check(root, config)
        if args.command == "impact":
            report, found = impact(root, args.id)
            print("\n".join(found))
            return report
    finally:
        os.close(fd)
    return False



# The optional setup path uses the ordinary templates. Installing never accesses a conversation.
class SetupError(ValueError):
    pass


def need(ok, message):
    if not ok:
        raise SetupError(message)


def installation(root):
    """Distinguish a fresh checkout from other versions, partial installs and existing trust."""
    top = git(root, "rev-parse", "--show-toplevel")
    need(not top.returncode and Path(top.stdout.rstrip("\n")).resolve() == root,
         "Run at the top of an existing local Git project, or give --root.")
    need(root != Path(__file__).resolve().parent, "Use a separate project, outside the tool directory.")
    cfg = path_guard(root, root / FOLDER / "config.yml")
    script = path_guard(root, root / "scripts/tabulex.py")
    if not cfg.exists():
        need(not script.exists() and not cfg.parent.exists() and
             not path_guard(root.parent, private_folder(root)).exists(),
             "Existing files or private history found. Check this copy before installing.")
        return None
    need(script.is_file() and script.read_bytes() == Path(__file__).read_bytes(),
         "Different or missing installed script. Setup does not upgrade or replace it.")
    document_paths(root)
    return load_config(root)


def setup_plan(root, args):
    """Render the real templates away from the checkout, including the desired guide additions."""
    source = Path(__file__).resolve().parent
    templates = [source / x for x in (("template", "template-ko") if args.lang == "ko" else ("template",))]
    need(valid_notice(source / "template/scripts/TABULEX-LICENSE.txt"),
         "Missing or inconsistent scripts/TABULEX-LICENSE.txt. Use a complete distribution.")
    for folder in templates + ([source / "template-extended"] if args.extended else []):
        need(folder.is_dir() and not folder.is_symlink() and not any(p.is_symlink() for p in folder.rglob("*")),
             "Run setup from a complete review copy with the template folders.")
    before = {}
    # Keep an existing CLAUDE.md -> AGENTS.md link pointing to the same local file.
    shared = (root / "CLAUDE.md").is_symlink() and os.readlink(root / "CLAUDE.md") in ("AGENTS.md", "./AGENTS.md")
    with tempfile.TemporaryDirectory() as td:
        scratch = Path(td).resolve() / root.name
        scratch.mkdir()
        for key in ("AGENTS.md", "CLAUDE.md"):
            if shared and key == "CLAUDE.md":
                need("AGENTS.md" in before, "The guide link must point to an existing local guide.")
                (scratch / key).symlink_to("AGENTS.md")
                continue
            guide = path_guard(root, root / key)
            if guide.exists():
                need(guide.is_file() and guide.stat().st_nlink == 1 and is_utf8(guide),
                     "Check the local guides. Setup needs regular UTF-8 files.")
                before[key] = guide.read_bytes()
                (scratch / key).write_bytes(before[key])
        report = populate(scratch, templates, args.lang, args.extended)
        need(not report.errors, "Could not prepare the templates.")
        add_to(scratch / "AGENTS.md", REVIEW_HINT[args.lang] + "\n")
        need(not check(scratch, documents=True).errors, "The guides or generated documents need review.")
        after = {p.relative_to(scratch).as_posix(): p.read_bytes() for p in scratch.rglob("*")
                 if p.is_file() and not p.is_symlink()}
    expected = {"AGENTS.md", "docs/STATUS.md", FOLDER + "/config.yml", FOLDER + "/README.md",
                FOLDER + "/CURRENT.md", ".github/workflows/decisions.yml", "scripts/tabulex.py",
                "scripts/TABULEX-LICENSE.txt"}
    if not shared:
        expected.add("CLAUDE.md")
    if args.extended:
        expected.add(FOLDER + "/EXTENDED.md")
    need(set(after) == expected, "Unexpected template inventory. Use an intact review copy.")
    for key in sorted(after):
        target = path_guard(root, root / key)
        need((key in before and after[key].startswith(before[key])) or not target.exists(),
             "Existing setup target. Inspect " + key + " before installing.")
        need(all(p.is_dir() for p in target.parents if p.exists()), "A parent folder is blocked.")
    return before, after


def install_plan(root, before, after, activate=None):
    """On a handled failure undo our own additions only. Do not overwrite a concurrent edit."""
    applied, created = [], []
    try:
        for key, content in sorted(after.items(), key=lambda pair: pair[0] in before):
            target = path_guard(root, root / key)
            if key in before:
                need(target.is_file() and target.stat().st_nlink == 1 and target.read_bytes() == before[key],
                     "A guide changed during setup. Check the current files.")
                if before[key] == content:
                    continue
                with target.open("r+b") as stream:
                    stream.seek(0, os.SEEK_END)
                    applied.append((key, target.stat().st_ino))
                    stream.write(content[len(before[key]):])
                    stream.flush()
                    os.fsync(stream.fileno())
            else:
                parent = root
                for part in Path(key).parts[:-1]:
                    parent = parent / part
                    if not parent.exists():
                        parent.mkdir()
                        created.append(parent)
                with tempfile.NamedTemporaryFile(dir=target.parent) as staged:
                    staged.write(content)
                    staged.flush()
                    os.fsync(staged.fileno())
                    os.link(staged.name, target)
                    applied.append((key, os.fstat(staged.fileno()).st_ino))
                sync_directory(target.parent)
        report = check(root, documents=True)
        need(not report.errors, "Check local settings and references, then retry setup.")
        if activate:
            activate()
        return report
    except BaseException:
        for key, ino in reversed(applied):
            try:
                path = path_guard(root, root / key)
                if path.stat().st_ino != ino or path.read_bytes() != after[key]:
                    continue
                if key in before:
                    with path.open("r+b") as stream:
                        stream.truncate(len(before[key]))
                else:
                    path.unlink()
            except (OSError, ValueError):
                pass
        for folder in reversed(created):
            try:
                folder.rmdir()
            except OSError:
                pass
        raise


# Local observation is installed with setup. No global settings or credentials.
BASE_MIT_SHA = "753267056c511b4a9481f9b5bc031e46a1033df35b544ace4c4e20d01846b66b"
LOCAL_WATCH = ".git/tabulex-observer-v1"
CLIENT_FILES = {"codex": ".codex/hooks.json", "claude": ".claude/settings.local.json"}
TARGET_SCRIPT = "scripts/tabulex.py"


def regular_local(root, rel):
    target = path_guard(root, root / rel)
    need(not target.exists() or (target.is_file() and target.stat().st_nlink == 1),
         "Expected one regular local file.")
    return target


def client_settings(root, service, build):
    import shlex
    python = str(Path(sys.executable).absolute())
    library = str(Path(yaml.__file__).resolve().parents[1])
    need(all(c.isprintable() for c in python + library), "Use a regular installation path.")
    events = [e for e in OBS_HOOKS if service == "codex" or e != "Interrupt"]
    # Avoid copying the private checkout path into project settings.
    # A hook may start in a subdirectory. Never select an arbitrary local
    # runner by name or accept checkout paths supplied in hook input.
    client = ("import os,sys,hashlib,runpy;from pathlib import Path;"
              "h=lambda b:hashlib.sha256(b).hexdigest();p=Path.cwd().resolve();"
              "r=next((x for x in (p,*p.parents) if h(os.fsencode(x))==sys.argv[1]),None);"
              "r or sys.exit(1);f=r/'.git/tabulex-observer-v1/runner.py';"
              "(f.resolve()==f and h(f.read_bytes())==sys.argv[2]) or sys.exit(1);"
              "sys.path.insert(0,sys.argv[3]);sys.argv=[str(f),'observe',sys.argv[4],'--root',str(r)];"
              "runpy.run_path(str(f),run_name='__main__')")
    cmd = shlex.join([python, "-I", "-B", "-c", client, digest(os.fsencode(root)),
                      build, library, service])
    settings = {"hooks": {e: [{"hooks": [{"type":"command", "command": cmd}]}] for e in events}}
    return (canonical(settings) + "\n").encode()


def watch_plan(root):
    """Only a standalone checkout with a private Git directory can own the runner."""
    import shlex
    out, files = {}, {}
    gd = root / ".git"
    if (not gd.is_dir() or gd.is_symlink() or (gd / "commondir").exists() or
            Path(os.fsdecode(obs_git(root, "rev-parse", "--absolute-git-dir").rstrip(b"\n"))) != gd):
        return {"local": "unavailable"}, files
    try:
        import sqlite3
        obs_git(root, "rev-parse", "--show-object-format")
    except (ImportError, subprocess.CalledProcessError):
        return {"local": "unavailable"}, files
    folder = path_guard(root, root / LOCAL_WATCH)
    if folder.exists():
        return watch_report(root), files
    # Use an immutable copy outside the working tree, never the script on a newly checked-out branch.
    runner = folder / "runner.py"
    paths = [str(Path(sys.executable).absolute()), str(Path(yaml.__file__).resolve().parents[1]),
             str(runner), str(root)]
    need(not any('\n' in x or '\r' in x for x in paths), "Newlines in installation paths are unsupported.")
    python, library, code, checkout = paths
    bootstrap = ("import runpy,sys;sys.path.insert(0,sys.argv.pop(1));"
                 "sys.argv.pop(0);runpy.run_path(sys.argv[0],run_name='__main__')")
    def command(service):
        return shlex.join([python, "-I", "-B", "-c", bootstrap, library, code, "observe",
                           service, "--root", checkout])
    out["local"] = "enabled"
    hook = ".git/hooks/post-commit"
    if (git(root, "config", "--get", "core.hooksPath").returncode != 1
            or (gd / "hooks").is_symlink() or (gd / "hooks").exists() and not (gd / "hooks").is_dir()
            or (root / hook).exists() or (root / hook).is_symlink()):
        out["git"] = "existing-hook-preserved"
    else:
        out["git"] = "installed"
        files[hook] = ("#!/bin/sh\numask 077\n[ \"$(pwd -P)\" = " + shlex.quote(checkout) +
                       " ] || exit 1\nexec " + command("git") + "\n").encode()
    for service, rel in CLIENT_FILES.items():
        dest = root / rel
        if (not dest.parent.exists() and not (Path.home() / dest.parent.name).is_dir()
                and not (service == "claude" and os.environ.get("CLAUDE_CONFIG_DIR")
                         and Path(os.environ["CLAUDE_CONFIG_DIR"]).is_dir())):
            out[service] = "not-detected"
            continue
        if (dest.parent.is_symlink() or (dest.parent.exists() and not dest.parent.is_dir())
                or dest.exists() or dest.is_symlink() or obs_git(root, "ls-files", "--", rel)):
            out[service] = "existing-settings-preserved"
            continue
        files[rel] = client_settings(root, service, digest(Path(__file__).read_bytes()))
        out[service] = "configured-unverified"
    return out, files


def watch_report(root, expected=None):
    folder = root / LOCAL_WATCH
    if not (root / ".git").is_dir() or (root / ".git").is_symlink():
        return {"local":"unavailable"}
    if not folder.exists():
        return {"local":"absent"}
    try:
        protected(folder)
        meta = regular_local(root, LOCAL_WATCH + "/install.json")
        protected(meta)
        state = unique_json(meta.read_text(encoding="utf-8"))
        expected = expected or digest(Path(__file__).read_bytes())
        if (state["root"] != digest(os.fsencode(root)) or state["version"] != expected
                or digest(regular_local(root, LOCAL_WATCH+"/runner.py").read_bytes()) != expected):
            return {"local":"different-installation"}
        result = dict(state["connections"])
        for service, rel in dict(CLIENT_FILES, git=".git/hooks/post-commit").items():
            if rel in state["files"]:
                f = regular_local(root, rel)
                if not f.exists() or digest(f.read_bytes()) != state["files"][rel] or (
                        service=="git" and (not os.access(f,os.X_OK) or
                        git(root,"config","--get","core.hooksPath").returncode!=1)) or (
                        service!="git" and (obs_git(root,"ls-files","--",rel) or
                        git(root,"check-ignore","-q","--",rel).returncode!=0)):
                    result[service] = "changed"
        db = obs_db(root,False)
        try:
            if not lab_enabled(db) or db.execute("PRAGMA quick_check").fetchone()!=("ok",):
                result["local"]="unavailable"
        finally:
            db.close()
        return result
    except (OSError, KeyError, TypeError, ValueError, subprocess.CalledProcessError, ImportError):
        return {"local":"unavailable"}
    except Exception:
        return {"local":"unavailable"}


def change_file(path, before, after, mode):
    """Change a known regular file only, keeping its original permissions."""
    need(not path.is_symlink() and path.is_file() and path.stat().st_nlink==1
         and path.read_bytes()==before, "File changed during setup.")
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
        tmp.write(after)
        tmp.flush()
        os.fchmod(tmp.fileno(),mode)
        os.fsync(tmp.fileno())
    try:
        need(not path.is_symlink() and path.stat().st_nlink==1 and path.read_bytes()==before,
             "File changed during setup.")
        os.replace(tmp.name,path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def wire_local(root, plan, old=None):
    """Prepare an observer before publishing connections. Restore owned files on handled failure."""
    status, files = plan
    target = regular_local(root,TARGET_SCRIPT)
    src = Path(__file__).read_bytes()
    folder = root / LOCAL_WATCH
    added, made = [], []
    def publish(rel, raw, mode=0o600):
        path = regular_local(root, rel)
        if not path.parent.exists():
            path.parent.mkdir(mode=0o700)
            made.append(path.parent)
        install_private(path,raw)
        added.append((path,raw))
        path.chmod(mode)
    exclude = None
    db_created = False
    swapped = False
    try:
        if old is not None:
            original, mode = old
            need(status.get("local")=="enabled" and not folder.exists(),
                 "Updating requires a free local recovery directory.")
            change_file(target,original,src,mode)
            swapped=True
        if status.get("local")!="enabled" or folder.exists():
            return status
        folder.mkdir(mode=0o700)
        made.append(folder)
        publish(LOCAL_WATCH+"/runner.py",src)
        record = dict(root=digest(os.fsencode(root)),version=digest(src),connections=status,
                      files={k:digest(v) for k,v in files.items()},previous=None)
        if swapped:
            publish(LOCAL_WATCH+"/previous.py",original)
            record.update(previous=digest(original),mode=mode)
        ignored = ["/"+k for k in CLIENT_FILES.values() if k in files]
        if ignored:
            path=regular_local(root,".git/info/exclude")
            prior=path.read_bytes() if path.exists() else None
            suffix=("\n# Tabulex local client files\n"+"\n".join(ignored)+"\n").encode()
            record["exclude"] = digest(prior) if prior is not None else None
            if prior is not None:
                change_file(path,prior,prior+suffix,path.stat().st_mode & 0o777)
                exclude=(path,prior,suffix)
            else:
                publish(".git/info/exclude",suffix)
            for name in ignored:
                need(git(root,"check-ignore","-q","--",name[1:]).returncode==0,
                     "Local client settings must remain untracked.")
        db_created=True
        db=obs_db(root,True)
        try:
            obs_scan(root, db, "init",True)
            enable_review(db,root)
            db.commit()
        finally:
            db.close()
        publish(LOCAL_WATCH+"/install.json",(canonical(record)+"\n").encode())
        for rel,raw in files.items():
            publish(rel,raw,0o700 if rel.startswith(".git/") else 0o600)
        need(watch_report(root)==status,"Local installation did not verify.")
        return status
    except BaseException:
        for p,raw in reversed(added):
            if not p.is_symlink() and p.is_file() and p.stat().st_nlink==1 and p.read_bytes()==raw:
                p.unlink()
        if exclude:
            path,prior,suffix=exclude
            if path.read_bytes()==prior+suffix:
                change_file(path,prior+suffix,prior,path.stat().st_mode & 0o777)
        if db_created:
            for name in ("events.db","events.db-journal"):
                p=folder/name
                if p.is_file() and not p.is_symlink() and p.stat().st_nlink==1:
                    p.unlink()
        for d in reversed(made):
            try:
                d.rmdir()
            except OSError:
                pass
        if swapped and target.read_bytes()==src:
            change_file(target,src,original,mode)
        raise


# Only exact builds with compatible stores belong here. A future publisher adds
# this release's digest to the next build, never a local project's replacement.
PREVIOUS_OBSERVERS = {
    "201e4e80a7aae80a31b5335c86d3d26a9a7bf39e73da1aa3a2eb46906c5df4f8": "2.1.0-rc.1",
    "abea67ffeb4a34f2876520fac05dac812be1e9ffaffa3dc8caaf8e0f27d3b18e": "2.1.0-rc.2",
    "1654214918fe530964068e2d459368da879f51a961c63d9290f632af4a3baff6": "2.1.0-rc.3",
}


def managed_change(root, args, before, after, restoring=False):
    """Exchange the checked executable, runner and attached local hooks as one repairable step."""
    old, new = digest(before), digest(after)
    folder = path_guard(root, root/LOCAL_WATCH)
    protected(folder)
    meta = regular_local(root, LOCAL_WATCH+"/install.json")
    raw = meta.read_bytes()
    state = unique_json(raw)
    allowed = set(CLIENT_FILES.values()) | {".git/hooks/post-commit"}
    report = watch_report(root, old)
    need(report.get("local") == "enabled" and report == state["connections"]
         and set(state["files"]) <= allowed and "changed" not in report.values(),
         "Check the installed runner, observation store and managed connections.")
    target = regular_local(root, TARGET_SCRIPT)
    runner = regular_local(root, LOCAL_WATCH+"/runner.py")
    protected(runner)
    need(target.read_bytes() == before == runner.read_bytes(), "Check the installed version.")
    keep = folder/("update-"+(old if restoring else new))
    replacement = dict(state, version=new, files=dict(state["files"]))
    updates = [(target, before, after), (runner, before, after)]
    legacy = PREVIOUS_OBSERVERS.get(new if restoring else old) == "2.1.0-rc.1"
    saved = {}
    for service, rel in CLIENT_FILES.items():
        if rel in state["files"]:
            f = regular_local(root, rel)
            b = f.read_bytes()
            need(digest(b) == state["files"][rel], "Check the managed connection.")
            if legacy and restoring:
                updated = group_file(keep, service+".before")
            elif legacy:
                saved[service+".before"] = b
                updated = client_settings(root, service, new)
            else:
                need(old.encode() in b, "Check the managed hook pin.")
                updated = b.replace(old.encode(), new.encode())
            updates.append((f,b,updated))
            replacement["files"][rel] = digest(updated)
    if restoring:
        previous = group_file(keep, "install.json")
        expected = unique_json(previous)
        replacement.pop("revert", None)
        if "revert" in expected:
            replacement["revert"] = expected["revert"]
        need(expected == replacement and state.get("revert") == [new, digest(previous)],
             "The previous connection set no longer matches.")
        newmeta = previous
    else:
        replacement["revert"] = [old, digest(raw)]
        newmeta = (canonical(replacement)+"\n").encode()
    updates.append((meta, raw, newmeta))
    if not restoring and (keep.is_symlink() or keep.exists()):
        protected(keep)
        need(group_file(keep, "previous.py") == before and group_file(keep, "install.json") == raw
             and all(group_file(keep, name) == buf for name, buf in saved.items()),
             "A different rollback copy already exists. Check it first.")
    if args.dry_run:
        return report
    if not restoring and not keep.exists():
        keep.mkdir(mode=0o700)
        install_private(keep/"previous.py", before)
        install_private(keep/"install.json", raw)
        for name, buf in saved.items():
            install_private(keep/name, buf)
    done = []
    try:
        for f, previous, changed in updates:
            mode = f.stat().st_mode & 0o777
            change_file(f, previous, changed, mode)
            done.append((f, previous, changed, mode))
        need(watch_report(root, new) == report, "Check the updated connection set.")
    except BaseException:
        for f, previous, changed, mode in reversed(done):
            change_file(f, changed, previous, mode)
        raise
    return report


def managed_upgrade(root, args, prior):
    config = load_config(root)
    need(root == Path(git(root,"rev-parse","--show-toplevel").stdout.rstrip("\n")).resolve()
         and valid_notice(root/"scripts/TABULEX-LICENSE.txt") and (not args.extended or config["extended"])
         and (not args.phrase or "initial-appointment" in config), "Check this installation and its MIT notice.")
    document_paths(root)
    result = setup_status(root, config)
    need(result["state"] != "no_local_ledger", "Restore the existing ledger before updating.")
    report = managed_change(root, args, prior, Path(__file__).read_bytes())
    return dict(result, connections=report, preview=args.dry_run, update_from=PREVIOUS_OBSERVERS[digest(prior)],
                next_step="Check app approvals and reconnect any shared group once its projects use this build.")


def integrated_setup(root,args):
    import fcntl
    fd=os.open(root,os.O_RDONLY)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX)
        script=regular_local(root,TARGET_SCRIPT)
        prior=script.read_bytes() if script.exists() else None
        if prior and digest(prior) in PREVIOUS_OBSERVERS:
            return managed_upgrade(root, args, prior)
        upgrade=prior is not None and digest(prior)==BASE_MIT_SHA
        if upgrade:
            need(root==Path(git(root,"rev-parse","--show-toplevel").stdout.rstrip("\n")).resolve()
                 and valid_notice(root/"scripts/TABULEX-LICENSE.txt"),"Check the installed project and MIT notice.")
            document_paths(root)
            config=load_config(root)
        else:
            config=installation(root)
        plan=watch_plan(root)
        result=dict(connections=plan[0])
        if config is not None:
            need((not args.extended or config["extended"]) and (not args.phrase or "initial-appointment" in config),
                 "Setup will not change existing settings.")
            result.update(setup_status(root,config))
            if upgrade:
                need(result["state"]!="no_local_ledger","Restore the existing review history before updating.")
                need(plan[0].get("local")=="enabled" and not (root/LOCAL_WATCH).exists(),
                     "Updating requires a free local recovery directory.")
                result["update_from"]="2.0.0"
            if args.dry_run:
                result["preview"]=True
            else:
                wire_local(root,plan,(prior,script.stat().st_mode & 0o777) if upgrade else None)
            return result
        before,after=setup_plan(root,args)
        ko=args.lang=="ko"
        if args.dry_run:
            return dict(result,state="preview",phrase_required=True,bound=False,
                        create=sorted(set(after)-set(before) | {x for x in plan[1] if x in CLIENT_FILES.values()}),
                        append=sorted(k for k in before if before[k]!=after[k]),
                        next="미리보기예요." if ko else "Preview only.")
        report=install_plan(root,before,after,activate=lambda:wire_local(root,plan))
        return dict(result,state="installed",bound=False,language=args.lang,warnings=len(report.warnings),
                    **initial_options(root,ko,required=True))
    finally:
        os.close(fd)


def initial_options(root, ko, required):
    if ko:
        message = "문서 검사를 쓸 수 있어요. 지정 전에 docs/STATUS.md와 docs/decisions/config.yml을 확인해요. "
        message += ("원하면 선택한 에이전트 대화에 아래 지정 문구를 그대로 보내세요." if required else
                    "원하면 선택한 에이전트 대화에서 직접 지정하거나 지정 문구를 보내세요.")
    else:
        message = "Document checks are ready. Review docs/STATUS.md and docs/decisions/config.yml before binding. "
        message += ("For optional review send the exact phrase in the chosen conversation." if required else
                    "For optional review appoint the chosen conversation directly or send the phrase.")
    return dict(next=message, phrase_required=required, phrase=appointment_phrase(root, ko))


def setup_status(root, config):
    if config is None:
        return {"state": "not_installed", "next": "Run setup from the unpacked review copy."}
    ko = config["language"] == "ko"
    report = check(root, documents=True)
    need(not report.errors, "Run check --documents to diagnose the shared files.")
    status = dict(language=config["language"], documents=True, warnings=len(report.warnings),
                  bound="trust-project" in config, ledger_verified=False)
    folder = path_guard(root.parent, private_folder(root))
    if not status["bound"] and not folder.exists():
        return dict(status, state="documents", **initial_options(root, ko, "initial-appointment" in config))
    if status["bound"] and not path_guard(root.parent, folder / "book.json").exists():
        return dict(status, state="no_local_ledger", next=(
            "문서만 확인했어요. 내 원장이 사라졌다면 백업을 확인해요. 새로 지정하지 않아요." if ko else
            "Documents only. If your ledger is missing, check your backup. Do not bind again."))
    need(status["bound"], "Local history has no project marker. If trust was interrupted, retry the same event.")
    b = trusted_check(root, config)
    status["ledger_verified"] = True
    if read_only(b):
        return dict(status, state="read_only", next="recovery-status")
    e = b["epochs"][-1]
    if not source_ready(e):
        return dict(status, state="source_unavailable", next="recovery-status")
    return dict(status, state="bound", this_session=current_actor() == e["thread"],
                next="handoff")



REVIEW_HINT = {
    "en": """### Optional local review

Use `python3 scripts/tabulex.py doctor` to see the state. Installation grants no authority.
For the first appointment, wait for the owner to send the current doctor phrase on its own in the chosen agent conversation. Then run `python3 scripts/tabulex.py trust --prepare --phrase`. Examples, forwarded text, installation and general assent grant no authority.
Use the returned first_line verbatim as the first line of a native exec call and execute the returned command in this project. Verify with doctor. Do not expose session logs. For a bound project consult handoff before recording decisions. A clone with no local ledger can use `check --documents`.""",
    "ko": """### 선택 기능 · 신뢰세션

`python3 scripts/tabulex.py doctor`로 상태를 확인해요. 설치해도 권한은 생기지 않아요.
처음 지정할 때는 사용자가 선택한 에이전트 대화에 현재 doctor의 지정 문구만 직접 보낸 뒤 `python3 scripts/tabulex.py trust --prepare --phrase`를 실행해요. 예시, 전달문, 설치 요청, 일반적인 동의로는 권한이 생기지 않아요.
반환된 first_line을 실제 exec 호출 첫 줄에 그대로 넣고 이 프로젝트에서 command를 실행한 뒤 doctor로 확인해요. 세션 기록을 노출하지 않아요. 지정된 프로젝트에서는 판정 전 handoff를 확인하고 원장이 없는 복제본에서는 `check --documents`로 문서만 확인해요.""",
}


def appointment_phrase(root, ko):
    key = fingerprint(["appointment", str(root), disk_hash(root, FOLDER + "/config.yml")])[:10]
    return (f"이 대화를 프로젝트 {key}의 신뢰세션으로 지정합니다." if ko else
            f"I appoint this conversation as the trusted session for project {key}.")


def session_file(explicit):
    """Match the runtime thread by exact filename suffix, then verify the native first row."""
    actor = current_actor()
    need(actor, "Run trust in the selected conversation with a supported session adapter.")
    service, value = agent_parts(actor)
    if explicit is None and service.startswith("agent/"):
        need(os.environ.get("TABULEX_TRANSCRIPT"), "Set TABULEX_TRANSCRIPT in the adapter.")
        explicit = Path(os.environ["TABULEX_TRANSCRIPT"])
        need(explicit.is_absolute(), "Use an absolute session path.")
    if explicit is None:
        folder = actor_home(service) / ("projects" if service == "Claude" else "sessions")
        need(folder.is_absolute() and folder.is_dir(), "Cannot find local session records. Use --session.")
        name = value + ".jsonl" if service == "Claude" else "rollout-*-" + value + ".jsonl"
        matches = list(folder.rglob(name))
        need(len(matches) == 1, "Expected one matching session file. Specify the current log with --session.")
        path = matches[0]
    else:
        path = explicit.absolute()
    need(identify(path) == actor, "The local transcript belongs to a different conversation.")
    return path


def latest_user(path):
    """Take the last native user row only. Never search backwards for a more convenient answer."""
    log = actor_log(path)
    if log["service"] != "Codex":
        return adapter_user(log, path)
    # Start near the end of a potentially very large log. Widen only for a long turn.
    with path.open("rb") as stream:
        end = stream.seek(0, os.SEEK_END)
        span = 256 * 1024
        while True:
            start = max(0, end - span)
            stream.seek(start)
            if start:
                stream.readline()
            last = None
            while stream.tell() < end:
                pos = stream.tell()
                raw = stream.readline()
                need(raw.endswith(b"\n") and stream.tell() <= end, "The conversation is still being written. Retry.")
                if b'"role"' not in raw or b'"user"' not in raw:
                    continue
                row = unique_json(raw)
                p = row.get("payload")
                if (row.get("type") == "response_item" and isinstance(p, dict)
                        and p.get("type") == "message" and p.get("role") == "user"):
                    last = (pos, raw, p)
            if last is not None or not start:
                break
            span *= 2
    need(last is not None, "A current owner message is required.")
    pos, raw, p = last
    event = event_content({"service": "Codex"}, raw)
    need(event and event[0] == "user" and not event[3].lstrip().startswith(("<", "# Files ")),
         "Use a direct owner message with an address, outside any wrapper or attachment.")
    return {"id": text_field(event[1]), "at": pos, "sha256": digest(raw)}, event[3], p["content"]


def check_choice(root, config, choice, message, blocks):
    need(choice in ("current", "phrase"), "Unknown appointment method.")
    need(choice == "phrase" or "initial-appointment" not in config,
         "This installation requires the exact phrase shown by doctor.")
    if choice == "phrase":
        need(len(blocks) == 1 and message.strip() == appointment_phrase(root, config.get("language") == "ko"),
             "The latest owner message does not match the appointment phrase shown by doctor.")


def binding_bytes(root, project):
    return (root / FOLDER / "config.yml").read_bytes() + b"\ntrust-project: " + json.dumps(project).encode() + b"\n"


def appointment_proof(b, actor, grant, event, choice):
    # A consistency check over private inputs, not an identity credential or a semantic test.
    return fingerprint(["local-bind-v1", b["root"], b["project"], b["config"], b["legacy"],
                        actor, grant, event, choice])


def verify_appointment(b, rec):
    a = rec["action"]
    fields(a, ("op", "event", "project", "choice", "proof"))
    require(a["op"] == "bind" and a["choice"] in ("current", "phrase") and rec["grant"]
            and a["project"] == b["project"] and a["proof"] == appointment_proof(
                b, rec["thread"], rec["grant"], a["event"], a["choice"]), "invalid appointment receipt")


def prepare_choice(root, config, args, grant, message, blocks):
    choice = "phrase" if args.phrase else "current"
    check_choice(root, config, choice, message, blocks)
    event = "bind-" + os.urandom(12).hex()
    project = "project-" + event[5:]
    b = dict(root=str(root), project=project, config=digest(binding_bytes(root, project)), legacy=record_map(root))
    proof = appointment_proof(b, current_actor(), grant, event, choice)
    action = dict(op="bind", event=event, project=project, choice=choice, proof=proof)
    marker = "# TABULEX " if runtime_service() == "Claude" else MARKER.decode()
    return {"bound": False, "first_line": marker + canonical(action),
            "command": "python3 scripts/tabulex.py trust --event " + event,
            "event": event, "method": choice, "user_meaning_checked": False}


def appointment_retry(root, config, args, cfg):
    """An interrupted first bind may have installed the private book before its public marker."""
    expected = "project-" + args.event[5:]
    b = book_for(root, dict(config, **{"trust-project": expected}))
    rec = b["history"][0]
    need(len(b["history"]) == 1 and not b.get("moves") and not read_only(b)
         and rec["action"]["event"] == args.event and "proof" in rec["action"]
         and b["epochs"][0]["source"] == str(args.session) and source_ready(b["epochs"][0]),
         "A ledger already exists. Inspect it with doctor.")
    receipt_check(b, args.event)
    need(latest_user(args.session)[0] == rec["grant"], "The owner message changed after the interruption.")
    raw = binding_bytes(root, expected)
    need(b["config"] == digest(raw) and b["legacy"] == record_map(root)
         and b["pages"] == page_snapshot(root, b["pages"]), "The original setup files changed.")
    write_atom(cfg, raw)
    return {"bound": True, "generation": 1, "project": expected, "recovered": True}


def appoint_locked(root, args):
    config = installation(root)
    need(config is not None, "Run setup before designating a session.")
    folder = path_guard(root.parent, private_folder(root))
    if "trust-project" in config:
        if not args.prepare and folder.exists():
            b = trusted_check(root, config)
            need(not read_only(b) and len(b["epochs"]) == 1 and b["history"][0]["action"]["event"] == args.event
                 and "proof" in b["history"][0]["action"] and current_actor() == b["epochs"][0]["thread"],
                 "A session is already designated. Consult doctor.")
            return {"bound": True, "project": b["project"], "generation": 1, "already_applied": True}
        raise SetupError("This project is already bound. Use doctor, handover or the original backup.")
    need(not any((p / ".git").exists() for p in root.parents)
         and git(root.parent, "rev-parse", "--git-dir").returncode != 0,
         "The private ledger would be inside another Git repository.")
    need(not path_guard(root, root / VIEW).exists(), "An existing review index needs its original ledger.")
    need(not check(root, documents=True).errors, "Fix document errors before designating a session.")
    args.session = session_file(args.session)
    if folder.exists():
        need(not args.prepare and (folder / "book.json").is_file(), "Check existing local history with doctor.")
        return appointment_retry(root, config, args, root / FOLDER / "config.yml")
    grant, message, blocks = latest_user(args.session)
    if args.prepare:
        return prepare_choice(root, config, args, grant, message, blocks)
    args.project = "project-" + args.event[5:]
    args.grant = grant["id"]
    return bind_project(root, args, chosen=(grant, message, blocks))


def appoint(root, args):
    import fcntl
    if args.prepare:
        need(args.event is None and args.current != args.phrase,
             "Select --current for an explicit current designation or --phrase for an exact match.")
    else:
        need(not args.current and not args.phrase and re.fullmatch("bind-[0-9a-f]{24}", args.event or ""),
             "Use trust --prepare with --current or --phrase, then record the returned event.")
    need(path_guard(root, root / FOLDER).is_dir(), "Run setup first.")
    fd = os.open(root / FOLDER, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        return appoint_locked(root, args)
    finally:
        os.close(fd)

ONBOARD = ("setup", "doctor", "trust", "rollback")


def onboard(parser, args):
    import sqlite3
    allowed = {"--root"}
    if args.command == "rollback":
        allowed.add("--dry-run")
    if args.command == "setup":
        allowed.update(("--lang", "--extended", "--dry-run", "--phrase"))
    if args.command == "trust":
        allowed.update(("--prepare", "--event", "--current", "--phrase", "--session"))
    flags = [v.split("=", 1)[0] for v in sys.argv[1:] if v.startswith("--")]
    if args.id is not None or not set(flags) <= allowed or len(set(flags)) != len(flags):
        parser.error("unexpected, shortened or repeated option for " + args.command)
    try:
        root = args.root.resolve(strict=True)
        if args.command == "setup":
            result = integrated_setup(root, args)
        elif args.command == "rollback":
            result = rollback_project(root, args)
        elif args.command == "doctor":
            result = dict(setup_status(root, installation(root)), connections=watch_report(root))
            result["delivery"] = delivery_status(root, result, result["connections"])
        else:
            result = appoint(root, args)
        if (args.command == "setup" and not args.dry_run) or (args.command == "trust" and not args.prepare):
            group_offer(root, result, True)
        print(canonical(result))
        return 0
    except SetupError as error:
        print("BLOCK  " + str(error), file=sys.stderr)
    except (ValueError, TypeError, KeyError, IndexError, OverflowError, OSError, yaml.YAMLError,
            AttributeError, RecursionError, SystemExit, subprocess.CalledProcessError, sqlite3.Error):
        print("BLOCK  Check Git, file permissions, project settings and local review history. "
              "Keep existing files. Use check --documents to inspect the shared files.", file=sys.stderr)
    return 1


# Local observation cannot approve a decision.
OBS_BUILD = VERSION
OBS_HOOKS = ("SessionStart", "UserPromptSubmit", "PostToolUse", "PreCompact",
             "Stop", "Interrupt", "SessionEnd")


def obs_git(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return subprocess.run(["git", "--no-optional-locks", "-C", str(root), *args],
                          env=env, check=True, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE).stdout


def obs_db(root, new):
    """Activate only in an explicitly initialized, local Git checkout. One DB per worktree."""
    import sqlite3
    top = Path(os.fsdecode(obs_git(root, "rev-parse", "--show-toplevel").rstrip(b"\n")))
    require(root == top and (root / FOLDER / "config.yml").is_file(), "not a Tabulex root")
    gd = Path(os.fsdecode(obs_git(root, "rev-parse", "--absolute-git-dir").rstrip(b"\n")))
    folder = gd / "tabulex-observer-v1"
    db = folder / "events.db"
    if new:
        folder.mkdir(mode=0o700, exist_ok=True)
    protected(folder)
    if new:
        fd = os.open(db, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600)
        os.close(fd)
    protected(db)
    require(db.is_file() and db.stat().st_nlink == 1, "invalid event store")
    conn = sqlite3.connect(db.as_uri() + "?mode=rw", uri=True, timeout=8)
    try:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("BEGIN IMMEDIATE")
        if new:
            for sql in (
                "CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)",
                "CREATE TABLE files(pathhash TEXT PRIMARY KEY, stamp TEXT NOT NULL, category TEXT NOT NULL)",
                "CREATE TABLE events(seq INTEGER PRIMARY KEY, id TEXT UNIQUE, channel TEXT, kind TEXT, offset INTEGER)",
                "CREATE TABLE deltas(seq INTEGER, pathhash TEXT, old TEXT, new TEXT, groupname TEXT, PRIMARY KEY(seq,pathhash))",
                "CREATE TABLE cursors(id TEXT PRIMARY KEY, pos INTEGER, anchor TEXT, start INTEGER)",
            ):
                conn.execute(sql)
            conn.execute("INSERT INTO meta VALUES ('root',?)", (digest(os.fsencode(root)),))
            conn.execute("INSERT INTO meta VALUES ('nonce',?)", (os.urandom(24).hex(),))
        require(conn.execute("SELECT value FROM meta WHERE key='root'").fetchone() ==
                (digest(os.fsencode(root)),), "unrelated observer")
        return conn
    except BaseException:
        conn.close()
        raise


def obs_id(db, *fields):
    nonce = db.execute("SELECT value FROM meta WHERE key='nonce'").fetchone()[0]
    return fingerprint([nonce, *fields])


def obs_event(db, channel, kind, *parts, pos=None):
    db.execute("INSERT OR IGNORE INTO events(id,channel,kind,offset) VALUES (?,?,?,?)",
               (obs_id(db, channel, kind, *parts), channel, kind, pos))


def obs_group(path):
    if re.fullmatch(rb"docs/decisions/(?:inactive/)?DL_[^/]+[.]md", path):
        return "decision-file"
    if path.startswith((b"docs/decisions/", b"docs/research/", b"docs/evidence/")) or path == b"docs/STATUS.md":
        return "record"
    if path.endswith((b".md", b".rst", b".txt")):
        return "other-doc"
    return "work"


def obs_snapshot(root, db):
    """Use Git blob identities for clean files. Do not follow symlinks into private data."""
    import stat
    indexed = {}
    for line in obs_git(root, "ls-files", "--stage", "-z").split(b"\0"):
        if not line:
            continue
        meta, key = line.split(b"\t", 1)
        mode, oid, stage = meta.decode("ascii").split()
        require(stage == "0", "unmerged paths")
        indexed[key] = mode + ":" + oid
    algorithm = obs_git(root, "rev-parse", "--show-object-format").strip().decode("ascii")
    require(algorithm in ("sha1", "sha256"), "unsupported Git object format")
    dirty = obs_git(root, "ls-files", "-m", "-d", "-o", "--exclude-standard", "-z")
    for key in set(dirty.split(b"\0")) - {b""}:
        path = root / os.fsdecode(key)
        if not path.parent.is_relative_to(root) or path.parent.resolve() != path.parent:
            raise ValueError("changed parent")
        try:
            st = path.lstat()
        except (FileNotFoundError, NotADirectoryError):
            indexed.pop(key, None)
            continue
        if stat.S_ISLNK(st.st_mode):
            buf = os.fsencode(os.readlink(path))
            h = hashlib.new(algorithm, b"blob %d\0" % len(buf) + buf)
            mode = "120000"
        elif stat.S_ISREG(st.st_mode):
            h = hashlib.new(algorithm, b"blob %d\0" % st.st_size)
            with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    h.update(chunk)
            after = path.lstat()
            require((st.st_ino, st.st_mtime_ns, st.st_size) ==
                    (after.st_ino, after.st_mtime_ns, after.st_size), "concurrent write")
            mode = "100755" if st.st_mode & 0o111 else "100644"
        else:
            raise ValueError("unsupported dirty path")
        indexed[key] = mode + ":" + h.hexdigest()
    salt = db.execute("SELECT value FROM meta WHERE key='nonce'").fetchone()[0].encode()
    return {digest(salt + key): (stamp, obs_group(key)) for key, stamp in indexed.items()}


def obs_scan(root, db, trigger, initial=False):
    snap = obs_snapshot(root, db)
    previous = dict(db.execute("SELECT pathhash,stamp FROM files"))
    delta = [(key, previous.get(key), snap.get(key, (None,))[0]) for key in sorted(snap.keys() | previous.keys())
             if previous.get(key) != snap.get(key, (None,))[0]]
    if not initial and delta:
        groups = dict(db.execute("SELECT pathhash,category FROM files"))
        gen = db.execute("SELECT count(*) FROM events WHERE kind='snapshot'").fetchone()[0]
        obs_event(db, trigger, "snapshot", gen, delta)
        seq = db.execute("SELECT last_insert_rowid()").fetchone()[0]
        rows = [(seq, key, old, new, snap[key][1] if key in snap else groups[key])
                for key, old, new in delta]
        db.executemany("INSERT INTO deltas VALUES (?,?,?,?,?)", rows)
    db.executemany("DELETE FROM files WHERE pathhash=?", [(k,) for k, _, n in delta if n is None])
    db.executemany("INSERT OR REPLACE INTO files VALUES (?,?,?)",
                   [(k, n, snap[k][1]) for k, _, n in delta if n is not None])
    if not initial and lab_enabled(db):
        review_scan(root, db, delta, seq if delta else None)
    return 0 if initial else len(delta)


def obs_hook(db, service, payload, root):
    """Record only event addresses. A prompt-like event is never evidence of authorship."""
    event = payload["hook_event_name"]
    require(event in OBS_HOOKS, "unknown hook")
    session = text_field(payload["session_id"])
    cwd = Path(text_field(payload["cwd"]))
    require(cwd.is_absolute() and cwd.resolve().is_relative_to(root), "foreign checkout")
    ident = payload.get("tool_use_id") or payload.get("tool_call_id") or payload.get("turn_id")
    if event == "PostToolUse" and not (payload.get("tool_use_id") or payload.get("tool_call_id")):
        ident = None
    # Host events without a stable id are delivery observations, not unique human turns.
    if not ident:
        ident = fingerprint(payload)
    obs_event(db, service, event, session, ident)
    if event in ("SessionStart", "PreCompact", "Stop", "SessionEnd", "Interrupt"):
        # Only resume an explicitly enrolled cursor. Payloads cannot select new input files.
        path = payload.get("transcript_path")
        if path and isinstance(path, str):
            ident = obs_id(db, service.capitalize(), session, path)
            if db.execute("SELECT 1 FROM cursors WHERE id=?", (ident,)).fetchone():
                try:
                    log = transcript(path)
                    require(log["thread"] == session and log["service"].lower() == service, "source changed")
                    obs_replay(db, Path(path))
                except (OSError, ValueError, KeyError, IndexError, AttributeError, TypeError):
                    obs_event(db, "replay", "gap", ident, "missing-or-foreign")
    if event in ("SessionStart", "UserPromptSubmit", "PreCompact", "Stop", "SessionEnd", "Interrupt"):
        return obs_scan(root, db, service + "." + event)
    return 0


def obs_anchor(stream, pos):
    stream.seek(max(0, pos - 4096))
    return digest(stream.read(min(pos, 4096)))


def obs_replay(db, path, start=None, end=None):
    """Explicitly selected local range only. An incomplete tail stays pending, never gets skipped."""
    log = transcript(str(path))
    key = obs_id(db, log["service"], log["thread"], str(path))
    past = db.execute("SELECT pos,anchor,start FROM cursors WHERE id=?", (key,)).fetchone()
    pos = past[0] if past else start or 0
    origin = past[2] if past else pos
    require(start is None or start == origin, "cursor origin changed")
    with path.open("rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        limit = size if end is None else end
        if not 0 <= pos <= limit <= size or (past and obs_anchor(stream, pos) != past[1]):
            obs_event(db, "replay", "gap", key, pos)
            return "gap"
        if pos:
            stream.seek(pos - 1)
            require(stream.read(1) == b"\n", "not at a record boundary")
        stream.seek(pos)
        result = "current"
        while pos < limit:
            raw = stream.readline(limit - pos)
            if not raw.endswith(b"\n"):
                result = "partial"
                break
            try:
                event = event_content(log, raw)
                row = json.loads(raw)
                if event:
                    kind = {"user": "prompt-observed", "assistant": "reply-observed",
                            "call": "tool-call", "result": "tool-output"}.get(event[0])
                    if kind:
                        obs_event(db, "replay", kind, key, pos, digest(raw), pos=pos)
                elif (row.get("type") == "response_item" and
                      row.get("payload", {}).get("type") == "web_search_call"):
                    obs_event(db, "replay", "search-call", key, pos, digest(raw), pos=pos)
            except (TypeError, KeyError, ValueError, AttributeError):
                obs_event(db, "replay", "gap", key, pos)
                result = "gap"
                break
            pos = stream.tell()
        db.execute("INSERT OR REPLACE INTO cursors VALUES (?,?,?,?)", (key, pos, obs_anchor(stream, pos), origin))
    return result


def obs_status(db):
    events = {ch + "." + k: n for ch, k, n in db.execute(
        "SELECT channel,kind,count(*) FROM events GROUP BY channel,kind ORDER BY channel,kind")}
    pending = []
    for seq, channel, key, old, new, category in db.execute(
            "SELECT seq,channel,pathhash,old,new,groupname FROM deltas JOIN events USING(seq) ORDER BY seq,pathhash"):
        pending.append(dict(batch=seq, trigger=channel, file_id=key, before=old, after=new, category=category))
    # Co-change never proves coverage. Only decision files count as candidate records.
    recorded = {r["batch"] for r in pending if r["category"] == "decision-file"}
    for r in pending:
        if r["category"] != "work":
            r["state"] = "observation-only"
        elif r["batch"] in recorded:
            r["state"] = "cochange-unverified"
        else:
            r["state"] = "no-decision-file-delta"
    return dict(build=OBS_BUILD, indexed=db.execute("SELECT count(*) FROM files").fetchone()[0],
                events=events, pending=pending, cursors=[r[0] for r in db.execute("SELECT pos FROM cursors ORDER BY id")],
                authority="none", semantic_review=False)


# M04. Local research records are immutable and never evidence of operator approval.
R_REF = re.compile(r"RS_[A-Z0-9_]+_([0-9]{8})_[0-9]{3}[A-Z]?#[FAG][0-9]+")
R_OPS = {}


def lab_enabled(db):
    return bool(db.execute("SELECT 1 FROM meta WHERE key='review-v1'").fetchone())


def research_schema(db):
    db.execute("CREATE TABLE IF NOT EXISTS facts(ref TEXT PRIMARY KEY, rev TEXT UNIQUE, item TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS citations(ref TEXT PRIMARY KEY, target TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS edges(ref TEXT, unit TEXT, pin TEXT, PRIMARY KEY(ref,unit,pin))")


def research_rows(db):
    research_schema(db)
    result = {}
    for ref, rev, raw in db.execute("SELECT ref,rev,item FROM facts ORDER BY rowid"):
        data = unique_json(raw)
        require(fingerprint(data) == rev, "invalid research observation")
        result[ref] = dict(data, revision=rev)
    return result


def research_alias(db, ref):
    row = db.execute("SELECT target FROM citations WHERE ref=?", (text_field(ref),)).fetchone()
    return row[0] if row else ref


def rpath(root, name):
    p = Path(text_field(name))
    require(not p.is_absolute() and p.as_posix() == name and
            all(not x.startswith(".") for x in p.parts) and p.parts, "project files only")
    f = root / p
    require(f.resolve() == f and f.is_file() and f.stat().st_nlink == 1, "need a local regular file")
    return f


def rselect(data, selector):
    """A measured scalar, whole file, or one existing RS finding. Never evaluate project code."""
    if not selector:
        return digest(data)
    if selector.startswith("finding/"):
        meta, body = parse(data.decode("utf-8-sig"))
        require(not study_errors(meta, body, meta["id"]) and meta["status"] == "done", "not a finished study")
        n = int(selector.split("/")[1])
        require(n > 0, "positive finding index")
        return fingerprint(meta["findings"][n-1])
    import ast
    scope = ast.parse(data).body
    tokens = selector.split(".")
    for name in tokens[:-1]:
        matches = [node for node in scope if isinstance(node, ast.ClassDef) and node.name == name]
        require(len(matches) == 1, "unknown or ambiguous class")
        scope = matches[0].body
    values = []
    for node in scope:
        targets = ([node.target] if isinstance(node, ast.AnnAssign) else
                   node.targets if isinstance(node, ast.Assign) else [])
        if any(isinstance(x, ast.Name) and x.id == tokens[-1] for x in targets):
            values.append(ast.literal_eval(node.value))
    require(len(values) == 1 and type(values[0]) in (int, float, bool, str, type(None)), "need one scalar")
    return fingerprint(values[0])


def source_pin(root, loc):
    fields(loc, ("path",), ("select",))
    name, selector = loc["path"], loc.get("select", "")
    if selector:
        require(re.fullmatch(r"(?:finding/[1-9]\d*|[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)", text_field(selector)),
                "unknown selector")
    if selector.startswith("finding/"):
        require(name.startswith(STUDIES + "/RS_") and name.endswith(".md"), "expected a study")
    return rselect(rpath(root, name).read_bytes(), selector)


def new_fact(db, root, ref, raw):
    match = R_REF.fullmatch(text_field(ref))
    require(match and ANY_ID.fullmatch(ref.split("#")[0]), "bad observation reference")
    require(is_date(day_of(match[1])), "invalid reference date")
    fields(raw, ("kind", "text", "origin"), ("source", "supersedes", "opposes", "if_wrong"))
    data = dict(raw)
    require({"F": "fact", "A": "assumption", "G": "gap"}[ref.split("#")[1][0]] == data["kind"], "kind mismatch")
    for key in ("text", "origin"):
        data[key] = text_field(data[key]).strip()
    if data["kind"] == "assumption":
        text_field(data["if_wrong"])
    else:
        require("if_wrong" not in data, "not an assumption")
    if "source" in data:
        data["source_pin"] = source_pin(root, data["source"])
    for op in ("supersedes", "opposes"):
        if op in data:
            target = research_alias(db, data[op])
            require(target != ref and db.execute("SELECT 1 FROM facts WHERE ref=?", (target,)).fetchone(),
                    "unknown or circular reference")
            data[op] = target
    rev = fingerprint(data)
    existing = db.execute("SELECT target FROM citations WHERE ref=?", (ref,)).fetchone()
    same = db.execute("SELECT ref FROM facts WHERE rev=?", (rev,)).fetchone()
    target = same[0] if same else ref
    if existing:
        require(same and existing[0] == target, "immutable observation; add a correction")
        return target, False
    if not same:
        db.execute("INSERT INTO facts VALUES (?,?,?)", (ref, rev, canonical(data)))
    db.execute("INSERT INTO citations VALUES (?,?)", (ref, target))
    return target, not bool(same)


def note_cmd(db, root):
    items = unique_json(sys.stdin.read())
    require(isinstance(items, list) and items, "empty observations")
    research_schema(db)
    out = []
    for item in items:
        ref = item.pop("ref")
        target, added = new_fact(db, root, ref, item)
        out.append(dict(ref=ref, canonical=target, added=added))
    return {"items": out, "authority": "none"}


def research_state(db, root):
    items = research_rows(db)
    for ref, item in items.items():
        problems = []
        if "source" in item:
            try:
                if source_pin(root, item["source"]) != item["source_pin"]:
                    problems.append("source-changed")
            except (ValueError, IndexError, KeyError, TypeError, AttributeError, SyntaxError, OSError,
                    RecursionError, yaml.YAMLError):
                problems.append("source-unavailable")
        item["issues"] = problems
    for ref, item in items.items():
        for op in ("supersedes", "opposes"):
            if op in item:
                items[item[op]]["issues"].append(op + ":" + ref)
    return items


def research_cmd(db, root):
    return dict(items=research_state(db, root), citations=dict(db.execute(
        "SELECT ref,target FROM citations WHERE ref<>target")), authority="none")


R_OPS.update({"research": research_cmd, "note": note_cmd})


# M05. Private analytical edges can point at an existing ruling but cannot issue one.
def research_present(root):
    if not (root / ".git").exists():
        return False
    gd = Path(os.fsdecode(obs_git(root, "rev-parse", "--absolute-git-dir").rstrip(b"\n")))
    return (gd / "tabulex-observer-v1").is_dir()


def target_pin(root, unit, book):
    key, sep, n = text_field(unit).partition("#")
    require(ID.fullmatch(key) and (not sep or re.fullmatch("[1-9][0-9]*", n)), "invalid unit")
    if book:
        pin = role_pin(book, unit)
        _, state = role_rule(root, book, unit)
        require(state == "active", "inactive decision")
        return fingerprint([unit, pin["sha256"], pin["head"], pin["verdict"]])
    file = rpath(root, FOLDER + "/" + key + ".md")
    meta, _ = parse(file.read_text(encoding="utf-8-sig"))
    rules = meta["rule"]
    require(meta["id"] == key and meta["status"] == "accepted" and isinstance(rules, list)
            and (sep or len(rules) == 1), "not one active rule")
    return fingerprint([unit, meta.get("scope"), meta.get("area"), meta.get("decision-makers"),
                        rules[int(n or '1') - 1]])


def reference_book(root):
    config = load_config(root)
    if "trust-project" in config or private_folder(root).exists():
        return trusted_check(root, config)
    return None


def connect_cmd(db, root):
    items = research_state(db, root)
    entries = unique_json(sys.stdin.read())
    require(isinstance(entries, list) and entries, "choose specific references")
    book = reference_book(root)
    additions = 0
    for entry in entries:
        fields(entry, ("ref", "unit"))
        ref = research_alias(db, entry["ref"])
        require(ref in items and not items[ref]["issues"], "unknown or disputed reference")
        pin = target_pin(root, entry["unit"], book)
        additions += db.execute("INSERT OR IGNORE INTO edges VALUES (?,?,?)",
                                (ref, entry["unit"], pin)).rowcount
    return dict(added=additions, authority="none")


def edge_state(root, db, items):
    edges = db.execute("SELECT ref,unit,pin FROM edges ORDER BY unit,ref").fetchall()
    if not edges:
        return []
    book = reference_book(root)
    rows = []
    for ref, unit, pin in edges:
        require(ref in items, "missing linked observation")
        try:
            ok = target_pin(root, unit, book) == pin
        except (OSError, TypeError, ValueError, IndexError, KeyError, yaml.YAMLError):
            ok = False
        rows.append(dict(ref=ref, unit=unit, target_current=ok, issues=items[ref]["issues"]))
    return rows


def trace_cmd(db, root):
    query = unique_json(sys.stdin.read())
    fields(query, (), ("ref", "unit"))
    items = research_state(db, root)
    edges = edge_state(root, db, items)
    if "ref" in query:
        ref = research_alias(db, query["ref"])
        require(ref in items, "unknown item")
        edges = [e for e in edges if e["ref"] == ref]
    if "unit" in query:
        edges = [e for e in edges if e["unit"] == query["unit"]]
    return dict(edges=edges, authority="none")


def impact_research(root, key, report, decisions):
    db = obs_db(root, False)
    try:
        ref = research_alias(db, key)
        items = research_state(db, root)
        if ref not in items:
            raise SystemExit("tabulex: unrecognized local research reference")
        rows = [e for e in edge_state(root, db, items) if e["ref"] == ref]
    finally:
        db.close()
    # Old links do not silently migrate across a revised rule or a corrected premise.
    found = [ref + " (local research only)"]
    seen = set()
    for e in rows:
        flag = "target changed" if not e["target_current"] else ("revisit" if e["issues"] else "linked")
        found.append("  " + e["unit"] + " (" + flag + ")")
        if e["target_current"]:
            seen.add(e["unit"].partition("#")[0])
    queue = sorted(seen)
    for k in queue:
        for name, node in sorted(decisions.items()):
            if name in seen or node.status not in LIVE:
                continue
            if any(k in node.get(rel) for rel in ("depends-on", "carries-out", "supersedes")):
                seen.add(name)
                queue.append(name)
                found.append("    " + name + " (via " + k + ", document scope)")
    report.notes.append("Research links confer no authority. No state changed.")
    return report, found


def research_advisory(root, report):
    import sqlite3
    db = None
    try:
        if not research_present(root):
            return
        db = obs_db(root, False)
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='facts'").fetchone():
            return
        rows = edge_state(root, db, research_state(db, root))
        n = len({e["unit"] for e in rows if e["issues"] or not e["target_current"]})
        if n:
            report.notes.append(f"Local research: revisit {n} rule unit(s). Authority unchanged.")
        review_advisory(root, db, report)
    except (OSError, sqlite3.Error, ValueError, KeyError, IndexError, TypeError, AttributeError,
            subprocess.CalledProcessError, yaml.YAMLError):
        report.notes.append("Local research coverage unavailable. No authority change.")
    finally:
        if db is not None:
            db.close()


R_OPS.update({"connect": connect_cmd, "trace": trace_cmd})


# M06. Compare snapshots, never import or run the observed program.
def review_paths(root, db):
    salt = db.execute("SELECT value FROM meta WHERE key='nonce'").fetchone()[0].encode()
    files = obs_git(root, "ls-files", "-z", "-c", "-o", "--exclude-standard").split(b"\0")
    return {digest(salt + f): os.fsdecode(f) for f in files if f}


def source_shape(name, raw):
    import ast
    if name.endswith(".py"):
        tree = ast.parse(raw)
        symbols, scalars = [], {}
        def visit(nodes, prefix):
            for node in nodes:
                if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    if not node.name.startswith("_"):
                        symbols.append(digest((prefix + node.name).encode()))
                    if isinstance(node, ast.ClassDef):
                        visit(node.body, prefix + node.name + ".")
                elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                    names = [node.target] if isinstance(node, ast.AnnAssign) else node.targets
                    for target in names:
                        if isinstance(target, ast.Name) and node.value is not None:
                            key = digest((prefix + target.id).encode())
                            scalars[key] = digest(ast.dump(node.value).encode())
        visit(tree.body, "")
        return dict(kind="py", structure=digest(ast.dump(tree).encode()),
                    symbols=sorted(symbols), values=scalars)
    if name.lower().endswith((".txt", ".rst", ".md")):
        body = raw.decode("utf-8-sig")
        tokens = {"exception": r"\b(?:unless|except|only if|except when)\b|예외|경우에만|제외하고",
                  "limit": r"\b(?:never|forbidden|must not|do not|prohibit(?:ed)?|disallow)\b|금지|하지 않는다",
                  "allow": r"\b(?:may|allow(?:ed)?|can|permitted)\b|허용|할 수 있",
                  "require": r"\b(?:shall|must|required|always)\b|해야|반드시"}
        return dict(kind="text", structure=digest(body.strip().encode()),
                    terms={k: len(re.findall(v, body, re.I)) for k, v in tokens.items()})
    return dict(kind="opaque")


def revision_shape(root, db, key, version, name):
    if version is None:
        return {"kind": "absent"}
    saved = db.execute("SELECT shape FROM shapes WHERE file=? AND stamp=?", (key, version)).fetchone()
    if saved:
        return unique_json(saved[0])
    if not name or not version.startswith("100"):
        return {"kind": "unknown"}
    try:
        oid = version.split(":")[1]
        try:
            raw = obs_git(root, "cat-file", "blob", oid)
        except subprocess.CalledProcessError:
            raw = rpath(root, name).read_bytes()
            calc = hashlib.new("sha1" if len(oid) == 40 else "sha256", b"blob %d\0" % len(raw) + raw)
            if calc.hexdigest() != oid:
                return {"kind":"unknown"}
        shape = source_shape(name, raw)
    except (SyntaxError, OSError, ValueError, UnicodeError, RecursionError):
        return {"kind": "unknown"}
    db.execute("INSERT OR IGNORE INTO shapes VALUES (?,?,?)", (key, version, canonical(shape)))
    return shape


def change_signals(a, b, group):
    signals = []
    if "unknown" in (a["kind"], b["kind"]):
        return ["comparison-incomplete"]
    if b["kind"] == "absent":
        return ["file-removed"]
    if a["kind"] == "absent":
        return ["new-surface"] if group == "work" or b.get("symbols") else ["new-document"]
    if a["kind"] == b["kind"] == "py":
        if a["structure"] == b["structure"]:
            return ["same-python-tree"]
        if set(a["symbols"]) - set(b["symbols"]):
            signals.append("surface-removed")
        if set(b["symbols"]) - set(a["symbols"]):
            signals.append("new-surface")
        if a["values"] != b["values"]:
            signals.append("setting-changed")
        return signals or ["implementation-changed"]
    if a["kind"] == b["kind"] == "text":
        if a["structure"] == b["structure"]:
            return ["same-trimmed-text"]
        for term, count in a["terms"].items():
            if count != b["terms"][term]:
                signals.append(term + ("-added" if count < b["terms"][term] else "-removed"))
        if group == "decision-file":
            signals.append("decision-changed")
        return signals or ["document-changed"]
    return ["opaque-change"]


def enable_review(db, root):
    research_schema(db)
    if lab_enabled(db):
        return {"enabled": True, "new": False}
    db.execute("CREATE TABLE shapes(file TEXT,stamp TEXT,shape TEXT,PRIMARY KEY(file,stamp))")
    db.execute("CREATE TABLE reviews(seq INTEGER,file TEXT,signals TEXT,PRIMARY KEY(seq,file))")
    db.execute("INSERT INTO meta VALUES ('review-v1','active')")
    db.execute("INSERT INTO meta VALUES ('review-start',?)",
               (str(db.execute("SELECT COALESCE(max(seq),0) FROM events").fetchone()[0]),))
    obs_scan(root, db, "enable")
    return {"enabled": True, "new": True}


def review_scan(root, db, delta, seq):
    if seq:
        paths = review_paths(root, db)
        for key, old, new in delta:
            path = paths.get(key)
            group = db.execute("SELECT groupname FROM deltas WHERE seq=? AND pathhash=?", (seq,key)).fetchone()[0]
            a = revision_shape(root, db, key, old, path)
            b = revision_shape(root, db, key, new, path)
            signals = change_signals(a, b, group)
            if old and new and old.split(":")[0] != new.split(":")[0]:
                signals.append("mode-changed")
            db.execute("INSERT INTO reviews VALUES (?,?,?)", (seq, key, canonical(signals)))
    recover_open(root, db)


def review_items(db):
    require(lab_enabled(db), "not activated")
    return [dict(batch=seq, file_id=key, signals=unique_json(raw), before=old, after=new, group=group)
            for seq, key, raw, old, new, group in db.execute(
                "SELECT r.seq,r.file,r.signals,d.old,d.new,d.groupname FROM reviews r JOIN deltas d "
                "ON r.seq=d.seq AND d.pathhash=r.file ORDER BY r.seq,r.file")]


def review_cmd_local(db, root):
    items = research_state(db, root)
    return dict(observations=review_items(db), references=edge_state(root,db,items), authority="none",
                disputed=[ref for ref, item in items.items() if item["issues"]])


R_OPS.update({"enable": enable_review, "review": review_cmd_local})


# M07. Repair the local work record, never the user's decision history.
def recovery_schema(db):
    db.execute("CREATE TABLE IF NOT EXISTS recovered(ticket TEXT PRIMARY KEY, seq INTEGER, file TEXT, "
               "prior TEXT, current TEXT, reason TEXT, signals TEXT, proof TEXT, UNIQUE(seq,file))")
    db.execute("CREATE TABLE IF NOT EXISTS reminders(reader TEXT PRIMARY KEY, version TEXT)")


def recover_open(root, db):
    """Project append-only observations into replayable, unprivileged work tickets."""
    recovery_schema(db)
    rows = db.execute("SELECT d.seq,d.pathhash,d.old,d.new,d.groupname,r.signals FROM deltas d "
                      "LEFT JOIN reviews r ON d.seq=r.seq AND d.pathhash=r.file "
                      "LEFT JOIN recovered c ON c.seq=d.seq AND c.file=d.pathhash "
                      "WHERE c.seq IS NULL ORDER BY d.seq,d.pathhash").fetchall()
    for seq, key, old, new, group, raw in rows:
        signals = unique_json(raw) if raw else ["before-activation"]
        ticket = obs_id(db, "recovery", seq, key, old, new)
        past = db.execute("SELECT seq FROM recovered WHERE file=? AND reason='open' AND prior IS ? "
                          "ORDER BY seq DESC LIMIT 1", (key,new)).fetchone()
        if past:
            # Do not silently erase intervening work acknowledged by a trusted reviewer.
            acknowledged = db.execute("SELECT 1 FROM recovered WHERE file=? AND seq>=? AND reason IN ('reviewed','no-decision-needed')",
                                      (key,past[0])).fetchone()
        if past and not acknowledged:
            db.execute("UPDATE recovered SET reason='returned',proof=? WHERE file=? AND seq>=? AND reason='open'",
                       (ticket,key,past[0]))
            reason = "exact-return"
        elif signals in (["same-python-tree"], ["same-trimmed-text"]):
            reason = "structural-match"
        elif (group == "record" and signals in (["new-document"], ["document-changed"])) or (
                group == "other-doc" and signals in (["new-document"], ["document-changed"])):
            reason = "observed-document"
        else:
            reason = "open"
        db.execute("INSERT INTO recovered VALUES (?,?,?,?,?,?,?,NULL)",
                   (ticket,seq,key,old,new,reason,canonical(signals)))


def change_history(db, paths):
    """Every sampled file revision, including returns and ordinary documents.

    The delta table defines membership. Reconciliation can only affect ordering
    and annotations. A missing classification must never suppress a row.
    """
    rows = []
    for seq, key, old, new, group, channel, ticket, reason, raw in db.execute(
            "SELECT d.seq,d.pathhash,d.old,d.new,d.groupname,e.channel,c.ticket,c.reason,c.signals "
            "FROM deltas d LEFT JOIN events e ON e.seq=d.seq "
            "LEFT JOIN recovered c ON c.seq=d.seq AND c.file=d.pathhash ORDER BY d.seq,d.pathhash"):
        rows.append(dict(batch=seq, file_id=key, path=paths.get(key), before=old, after=new,
                         category=group, trigger=channel, ticket=ticket, state=reason or "unclassified",
                         signals=unique_json(raw) if raw else [],
                         priority="first" if reason in ("open",None) else "normal"))
    # Keep the file order inside a batch deterministic and the original
    # batch numbers intact, independently of review priority.
    return sorted(rows, key=lambda r: r["priority"]!="first")


def review_queue(db, root, private=False):
    require(lab_enabled(db), "not activated")
    # No consumer can close a ticket by declaring itself finished.
    pending = []
    summary = dict(db.execute("SELECT reason,count(*) FROM recovered GROUP BY reason"))
    for ticket, seq, hashed, prior, current, raw in db.execute(
            "SELECT ticket,seq,file,prior,current,signals FROM recovered WHERE reason='open' ORDER BY seq,file"):
        pending.append(dict(ticket=ticket,batch=seq,file_id=hashed,before=prior,after=current,
                            signals=unique_json(raw),basis="observed-change-only"))
    items = research_state(db,root)
    links = edge_state(root,db,items)
    affected = [e for e in links if e["issues"] or not e['target_current']]
    info = dict(open_changes=len(pending), revisit_units=len({e["unit"] for e in affected}),
                gaps=db.execute("SELECT count(*) FROM events WHERE kind='gap'").fetchone()[0],
                authority="none", history_count=db.execute("SELECT count(*) FROM deltas").fetchone()[0])
    if private:
        paths = review_paths(root, db)
        info["history"] = change_history(db, paths)
        info["history_scope"] = "all observed revisions since activation"
        info["semantic_review"] = False
        for row in pending:
            row['path'] = paths.get(row['file_id'])
        info.update(tickets=pending, affected=affected, counts=summary,
                    recovered=sum(summary.values()))
    return info


def repair_cmd(db, root):
    require(lab_enabled(db), "not activated")
    obs_scan(root, db, "recover")
    return review_queue(db, root, True)


# Close one review without adding a ruling. The existing observer is the only writer.
NO_DECISION = "no-decision-needed"


def review_disposition(db, root, data, *, verify=False):
    fields(data, ("ticket",) if verify else ("ticket", "event"))
    ticket = text_field(data["ticket"])
    require(lab_enabled(db), "observation is inactive")
    b = reference_book(root)
    require(b and not read_only(b) and not b.get("pending"), "no active review authority")
    speaker = b["epochs"][-1]
    require(current_actor() == speaker["thread"] and source_ready(speaker),
            "only the designated session can review")
    row = db.execute(
        "SELECT c.seq,c.file,c.prior,c.current,c.reason,c.proof FROM recovered c "
        "JOIN deltas d ON c.seq=d.seq AND c.file=d.pathhash "
        "AND c.prior IS d.old AND c.current IS d.new WHERE c.ticket=?", (ticket,)).fetchone()
    require(row, "unknown or inconsistent review")
    seq, key, before, after, state, saved = row
    require(ticket == obs_id(db, "recovery", seq, key, before, after), "wrong change identity")
    closed = state == NO_DECISION
    require(closed or (not verify and state == "open" and saved is None), "not an open review")
    if closed:
        stamp = unique_json(saved)
        fields(stamp, ("event", "generation", "native_call_sha256"))
        require(type(stamp["generation"]) is int and 1 <= stamp["generation"] <= len(b["epochs"]),
                "invalid review generation")
        epoch_info = b["epochs"][stamp["generation"] - 1]
        name = text_field(stamp["event"])
        require(verify or name == data["event"], "different closure already recorded")
    else:
        epoch_info, name = speaker, text_field(data["event"])

    # Never accept a marker from stdin, a pasted user message or another conversation.
    path = log_file(epoch_info["source"]) if closed else Path(speaker["source"])
    require(identify(path) == epoch_info["thread"], "wrong source")
    rec = read_action(path, name, epoch_info["start"])
    action = rec["action"]
    fields(action, ("project", "event", "op", "ticket", "before", "after", "reason"))
    text_field(action["reason"])
    require(action["op"] == "close-review" and action["project"] == b["project"]
            and action["ticket"] == ticket and action["before"] == before and action["after"] == after,
            "receipt does not cover this revision")
    proof = dict(event=name, generation=epoch_info["generation"], native_call_sha256=rec["hash"])
    if closed:
        require(proof == stamp, "closure proof does not match its original call")
    else:
        require(rec["at"] >= speaker["cursor"] and not any(
            x["call"] == rec["call"] or x["action"]["event"] == name for x in b["history"]),
            "stale or reused review event")
        # A later edit and an observed return to the same bytes are separate changes.
        # Do not scan new observations into the store while closing one ticket.
        require(not db.execute("SELECT 1 FROM deltas WHERE pathhash=? AND seq>?", (key, seq)).fetchone()
                and db.execute("SELECT stamp FROM files WHERE pathhash=?", (key,)).fetchone() ==
                (None if after is None else (after,))
                and obs_snapshot(root, db).get(key, (None,))[0] == after, "file revision changed")
        require(source_ready(speaker), "designated source changed")
        result = db.execute("UPDATE recovered SET reason=?,proof=? WHERE ticket=? "
                            "AND reason='open' AND proof IS NULL", (NO_DECISION, canonical(proof), ticket))
        require(result.rowcount == 1, "concurrent review")
    return dict(ticket=ticket, event=name, disposition=NO_DECISION, verified=True,
                changed=not closed, authority="none", decision_created=False)


def review_disposition_cli(root, verify):
    """Lock in ledger-then-observer order. Do not advance the decision cursor."""
    import fcntl
    data = unique_json(sys.stdin.read())
    fd = os.open(path_guard(root, root / FOLDER), os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        db = obs_db(root, False)
        try:
            result = review_disposition(db, root, data, verify=verify)
            db.commit()
            return result
        finally:
            db.close()
    finally:
        os.close(fd)


def resolve_change_cmd(db, root):
    """Only a replayable accepted decision explicitly citing this immutable ticket can cover it."""
    data = unique_json(sys.stdin.read())
    fields(data, ("ticket", "event", "unit"))
    ticket, name, unit = [text_field(data[k]) for k in ("ticket", "event", "unit")]
    require(lab_enabled(db), "not activated")
    obs_scan(root, db, "resolve")
    row = db.execute("SELECT file,current,reason,proof FROM recovered WHERE ticket=?", (ticket,)).fetchone()
    require(row and row[2] in ("open","reviewed"), "not pending")
    require((db.execute("SELECT stamp FROM files WHERE pathhash=?", (row[0],)).fetchone() or (None,))[0]
            == row[1], "newer revision")
    book = reference_book(root)
    require(book and not read_only(book), "a local writable ruling is required")
    proof = receipt_check(book, name)
    record = next(h["action"] for h in book["history"] if h["action"]["event"] == name)
    require(proof["operation"] == "decide" and record.get("note") == "review " + ticket + " " + unit,
            "missing exact cross-reference")
    decision = book["rows"][unit]
    require(decision["event"] == name and state_of(decision) == "active" and
            decision["verdict"] in ("session","operator"), "wrong or inactive ruling")
    require(row[3] in (None, proof["native_call_sha256"]), "different verification")
    db.execute("UPDATE recovered SET reason='reviewed',proof=? WHERE ticket=?",
               (proof["native_call_sha256"],ticket))
    return dict(ticket=ticket, covered=True, authority="none")


def review_advisory(root, db, report):
    if lab_enabled(db):
        row = db.execute("SELECT count(*) FROM recovered WHERE reason='open'").fetchone()
        if row[0]:
            report.notes.append(f"Local changes awaiting review: {row[0]}. No authority change.")


def with_observations(root, view, private):
    import sqlite3
    db = None
    try:
        if not research_present(root):
            return view
        db = obs_db(root, False)
        if lab_enabled(db):
            if private:
                # A direct private handoff also samples work left outside a commit.
                # This commits only observations. No rulings or read receipts.
                obs_scan(root, db, "private-handoff")
                db.commit()
            info = review_queue(db,root,private)
            if private or info['history_count'] or info['open_changes'] or info['revisit_units'] or info['gaps']:
                view['local_observations'] = info
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, IndexError, AttributeError,
            subprocess.CalledProcessError, yaml.YAMLError):
        view['local_observations'] = dict(coverage='unavailable',authority='none')
    finally:
        if db is not None:
            db.close()
    return view


# A hook invocation, a prepared message and its appearance in the transcript
# are three separate observations. None of them conveys approval.
def notice_receipt(epoch, message):
    return dict(thread=digest(epoch["thread"].encode()), offset=Path(epoch["source"]).stat().st_size,
                inode=epoch["inode"], notice=digest(message.encode()), build=VERSION)


def notice_state(epoch, receipt):
    if not receipt:
        return "unconfirmed"
    if (receipt["build"] != VERSION or not source_ready(epoch) or receipt["inode"] != epoch["inode"] or
            receipt["thread"] != digest(epoch["thread"].encode())):
        return "unconfirmed"
    # Compare an exact developer message after emission, never quoted user text.
    with Path(epoch["source"]).open("rb") as log:
        log.seek(receipt["offset"])
        for line in log:
            try:
                row = json.loads(line)
                service, thread = agent_parts(epoch["thread"])
                if service.startswith("agent/") and (row.get("agent") == service[6:] and row.get("session") == thread
                        and row.get("type") == "notice" and row.get("origin") == "host"
                        and digest(row["text"].encode()) == receipt["notice"]):
                    return "seen-in-transcript"
                item = row.get("payload", {})
                if (service == "Codex" and row.get("type") == "response_item" and item.get("type") == "message"
                        and item.get("role") == "developer" and any(
                            part.get("type") == "input_text" and digest(part["text"].encode()) == receipt["notice"]
                            for part in item["content"])):
                    return "seen-in-transcript"
            except (AttributeError, ValueError, KeyError, TypeError):
                continue
    return "emitted-unconfirmed"


def delivery_status(root, status, connections):
    if connections.get("local") != "enabled":
        return {"local": "unavailable"}
    import sqlite3
    try:
        db = obs_db(root, False)
        try:
            seen = dict(db.execute("SELECT key,value FROM meta WHERE key LIKE 'seen.%'"))
            result = {k: "event-observed" if seen.get("seen." + k) == VERSION else "unconfirmed"
                      for k in ("git", "claude", "codex", "agent")}
            if status.get("this_session"):
                hit = db.execute("SELECT value FROM meta WHERE key='local.notice'").fetchone()
                b = reference_book(root)
                result["handoff"] = notice_state(b["epochs"][-1], unique_json(hit[0]) if hit else None)
            return result
        finally:
            db.close()
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
        return {"local": "unknown"}


def host_context(db, service, payload, root):
    """Only fixed text and counts, never a synthetic user instruction or an extra request."""
    event = payload["hook_event_name"]
    if event not in ("SessionStart", "UserPromptSubmit"):
        return {}
    try:
        info = review_queue(db,root,True)
    except (ValueError, TypeError, IndexError, KeyError, OSError, AttributeError, yaml.YAMLError):
        # A broken or missing book must not roll back an observed change.
        return {}
    # Non-designated workers receive the established priority notice only.
    # Match the bound host and session, never a claimed role in a payload.
    history = []
    host = runtime_service()
    actual = current_actor()
    if actual and (service == host.lower() or (service == "agent" and host.startswith("agent/"))) and (
            payload["session_id"] == agent_parts(actual)[1]):
        try:
            b = reference_book(root)
            if (b and not read_only(b) and b["epochs"][-1]["thread"] == actual
                    and source_ready(b["epochs"][-1])):
                history = info["history"]
        except (ValueError, OSError, KeyError, TypeError, IndexError, yaml.YAMLError):
            pass
    key = obs_id(db, service, payload["session_id"])
    stamp = fingerprint([[r["ticket"] for r in info["tickets"]],info["affected"],info["gaps"],
                         [(r["batch"],r["file_id"],r["state"]) for r in history]])
    previous = db.execute("SELECT version FROM reminders WHERE reader=?", (key,)).fetchone()
    db.execute("INSERT OR REPLACE INTO reminders VALUES (?,?)", (key,stamp))
    counts = (info["open_changes"],info["revisit_units"],info["gaps"])
    if (previous == (stamp,) and (not history or event != "SessionStart")) or not (any(counts) or history):
        return {}
    msg = ("Tabulex observed %d unresolved changes, %d linked rules to revisit, %d coverage gaps. "
           "This notice grants no authority." % counts)
    if history:
        msg += (" Private handoff includes all %d observed revisions. Read local_observations.history "
                "from handoff --private, including normal priority and returns. Priority only sets order."
                % len(history))
        proof = notice_receipt(b["epochs"][-1], msg)
        db.execute("INSERT OR REPLACE INTO meta VALUES ('local.notice',?)", (canonical(proof),))
    else:
        msg += " Read the private review queue locally."
    return dict(hookSpecificOutput=dict(hookEventName=event,additionalContext=msg))


R_OPS.update({"recover":repair_cmd, "resolve-change":resolve_change_cmd})


# Recovery is local to the original checkout. The ledger has its own backup and recovery commands.
def observer_archive(root, args):
    import sqlite3
    folder = path_guard(root,root/LOCAL_WATCH)
    protected(folder)
    marker=regular_local(root,LOCAL_WATCH+"/install.json")
    protected(marker)
    identity=unique_json(marker.read_text(encoding="utf-8"))
    need(identity["root"]==digest(os.fsencode(root)),"Different checkout.")
    dest=regular_local(root,LOCAL_WATCH+"/events.db")
    outside=backup_path(root,args.file)
    if args.mode=="snapshot":
        protected(dest)
        need(not outside.exists(),"Choose a new backup name.")
        with tempfile.TemporaryDirectory(dir=folder) as work:
            copy=Path(work)/"snapshot.db"
            source=sqlite3.connect(dest.as_uri()+"?mode=ro",uri=True,timeout=8)
            try:
                source.execute("PRAGMA trusted_schema=OFF")
                target=sqlite3.connect(copy)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
            raw=copy.read_bytes()
    else:
        protected(outside)
        need(outside.is_file() and outside.stat().st_nlink==1 and not dest.exists()
             and not any(Path(str(dest)+x).exists() for x in ("-journal","-wal","-shm")),
             "Only recover a missing store with no outstanding journal.")
        raw=outside.read_bytes()
        need(digest(raw)==args.sha256,"Backup differs from saved digest.")
    with tempfile.TemporaryDirectory(dir=folder) as scratch:
        checked=Path(scratch)/"verified.db"
        install_private(checked,raw)
        db=sqlite3.connect(checked.as_uri()+"?mode=ro&immutable=1",uri=True)
        try:
            db.execute("PRAGMA trusted_schema=OFF")
            need(db.execute("PRAGMA integrity_check").fetchall()==[("ok",)]
                 and db.execute("SELECT value FROM meta WHERE key='root'").fetchone()==(identity['root'],)
                 and lab_enabled(db),"Store is damaged or belongs to another checkout.")
            totals={name:db.execute("SELECT count(*) FROM "+name).fetchone()[0]
                    for name in ("events","deltas","facts","edges","recovered")}
        finally:
            db.close()
    install_private(outside if args.mode=="snapshot" else dest,raw)
    return dict(sha256=digest(raw),counts=totals,authority="none",private=True)


def rollback_project(root, args):
    """Retain private history beside the detached installation. Never replace a modified hook."""
    import fcntl
    fd=os.open(root,os.O_RDONLY)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX)
        folder=path_guard(root,root/LOCAL_WATCH)
        protected(folder)
        meta=regular_local(root,LOCAL_WATCH+"/install.json")
        protected(meta)
        state=unique_json(meta.read_text(encoding='utf-8'))
        target=regular_local(root,TARGET_SCRIPT)
        src=target.read_bytes()
        if state.get("revert"):
            keep=path_guard(root, folder/("update-"+digest(src)))
            protected(keep)
            prior=group_file(keep, "previous.py")
            need(digest(prior) in PREVIOUS_OBSERVERS and src == Path(__file__).read_bytes(),
                 "Check the installed and previous builds.")
            managed_change(root, args, src, prior, True)
            version=PREVIOUS_OBSERVERS[digest(prior)]
            if args.dry_run:
                return dict(verified=True,restore=version,dry_run=True)
            return dict(restored=version,retained=keep.name,authority="none")
        prior=regular_local(root,LOCAL_WATCH+"/previous.py").read_bytes()
        need(state["root"]==digest(os.fsencode(root)) and state["version"]==digest(src)
             and digest(prior)==state["previous"]==BASE_MIT_SHA
             and digest(regular_local(root,LOCAL_WATCH+"/runner.py").read_bytes())==digest(src),
             "No verified 2.0.0 predecessor for this installation.")
        allowed=set(CLIENT_FILES.values()) | {".git/hooks/post-commit"}
        need(set(state["files"])<=allowed,"Unknown local file.")
        removed=[]
        for rel,sha in state["files"].items():
            p=regular_local(root,rel)
            need(p.exists() and digest(p.read_bytes())==sha and (
                rel.startswith(".git/") or not obs_git(root,"ls-files","--",rel)),
                "A managed file was changed or shared. Preserve it.")
            removed.append((p,p.read_bytes(),p.stat().st_mode & 0o777))
        ignored=["/"+x for x in CLIENT_FILES.values() if x in state["files"]]
        if ignored:
            path=regular_local(root,".git/info/exclude")
            raw=path.read_bytes()
            tail=("\n# Tabulex local client files\n"+"\n".join(ignored)+"\n").encode()
            head=raw[:-len(tail)]
            need(raw.endswith(tail) and (digest(head) if state["exclude"] is not None else None)==state["exclude"]
                 and (state["exclude"] is not None or not head),"Local excludes changed.")
            perm=path.stat().st_mode & 0o777
        need(state['mode'] in range(0o1000),"Unexpected original file mode.")
        retired=folder.with_name("tabulex-retained-"+os.urandom(8).hex())
        if args.dry_run:
            return dict(verified=True,restore="2.0.0",dry_run=True)
        changed=[]
        try:
            for p,data,mode in removed:
                need(p.read_bytes()==data and not p.is_symlink(),"Changed connection.")
                p.unlink()
                changed.append((p,data,mode))
            if ignored:
                if state['exclude'] is None:
                    path.unlink()
                    changed.append((path,raw,perm))
                else:
                    change_file(path,raw,head,perm)
            change_file(target,src,prior,state["mode"])
            folder.rename(retired)
        except BaseException:
            if target.read_bytes()==prior:
                change_file(target,prior,src,state["mode"])
            if ignored and path.is_file() and path.read_bytes()==head and state["exclude"] is not None:
                change_file(path,head,raw,perm)
            for p,data,mode in reversed(changed):
                if not p.exists():
                    install_private(p,data)
                    p.chmod(mode)
            raise
        return dict(restored="2.0.0",retained=retired.name,authority="none")
    finally:
        os.close(fd)


def observe_cli(argv):
    import sqlite3
    parser = argparse.ArgumentParser(description="Local change observation. No decision authority.")
    parser.add_argument("mode", choices=("init", "scan", "status", "git", "codex", "claude", "agent", "replay", "note", "research", "connect", "trace", "enable", "review", "recover", "resolve-change", "close-review", "verify-review", "snapshot", "restore-store"))
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--file", type=Path)
    parser.add_argument("--start", type=int)
    parser.add_argument("--end", type=int)
    parser.add_argument("--version", action="version", version=OBS_BUILD)
    parser.add_argument("--sha256")
    args = parser.parse_args(argv)
    archive=args.mode in ("snapshot","restore-store")
    if (args.mode=="restore-store") != (args.sha256 is not None):
        parser.error("restore-store requires --sha256")
    if (args.mode == "replay" or archive) != bool(args.file) or (args.mode != "replay" and
            (args.start is not None or args.end is not None)):
        parser.error("replay and private archives require --file. Only replay uses offsets.")
    try:
        root = args.root.resolve(strict=True)
        if archive:
            print(canonical(observer_archive(root,args)))
            return 0
        if args.mode in ("close-review", "verify-review"):
            print(canonical(review_disposition_cli(root, args.mode == "verify-review")))
            return 0
        db = obs_db(root, args.mode == "init")
        try:
            result = {}
            if args.mode in R_OPS:
                result = R_OPS[args.mode](db, root)
            elif args.mode in ("init", "scan", "git"):
                count = obs_scan(root, db, args.mode, args.mode == "init")
                if args.mode != "git":
                    result = dict(build=OBS_BUILD, changes=count)
            elif args.mode in ("codex", "claude", "agent"):
                payload = unique_json(sys.stdin.read())
                obs_hook(db, args.mode, payload, root)
                if lab_enabled(db):
                    result = host_context(db, args.mode, payload, root)
            elif args.mode == "replay":
                result = dict(state=obs_replay(db, args.file, args.start, args.end))
            else:
                result = obs_status(db)
            if args.mode in ("git", "codex", "claude", "agent"):
                db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", ("seen." + args.mode, VERSION))
            db.commit()
        finally:
            db.close()
        if args.mode != "git":
            print(canonical(result))
        return int(result.get("state") == "gap")
    except (OSError, sqlite3.Error, subprocess.CalledProcessError, KeyError, TypeError, AttributeError,
            ValueError, OverflowError, IndexError, SystemExit):
        print("Tabulex: observation unavailable; coverage unknown. No decision made.", file=sys.stderr)
        return 1


# A private, explicit group routes notifications. It has no decision operations.
GROUP_EVENTS = ("SessionStart", "UserPromptSubmit")


def group_home():
    base = actor_home(runtime_service())
    need(base.is_absolute() and base.is_dir() and not base.is_symlink(),
         "Select an existing local agent home.")
    base = base.resolve()
    need(not any((d/".git").exists() for d in (base, *base.parents))
         and all(c.isprintable() for c in str(base)), "Keep the group outside Git.")
    return base / "tabulex-group"


def group_file(folder, name, optional=False):
    p = path_guard(folder, folder/name)
    if optional and not p.exists():
        return None
    protected(p)
    need(p.is_file() and p.stat().st_nlink == 1, "Expected a private local file.")
    return p.read_bytes()


def group_member(root, ident, pin, member=None, transcript=None):
    import fcntl
    need(root.is_absolute() and root.resolve(strict=True) == root and root.is_dir(),
         "Check the project location.")
    fd = os.open(path_guard(root, root/FOLDER), os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for rel in (TARGET_SCRIPT, LOCAL_WATCH+"/runner.py"):
            need(digest(regular_local(root, rel).read_bytes()) == pin, "Use one build throughout the group.")
        for path in (private_folder(root), private_folder(root)/"book.json", root/LOCAL_WATCH):
            protected(path)
        book = reference_book(root)
        need(book and not read_only(book), "Each selected project needs an active appointment.")
        e = book["epochs"][-1]
        need(e["thread"] == ident and source_ready(e), "Check the designated session and its source.")
        if transcript:
            need(Path(transcript).resolve() == Path(e["source"]).resolve(), "Session source changed.")
        selected = dict(path=str(root), project=book["project"])
        if member is None:
            need(watch_report(root).get("local") == "enabled", "Check local observation.")
            return selected, e
        need(member == selected, "Project changed.")
        info = with_observations(root, {}, True)["local_observations"]
        need(info["history_count"] == len(info["history"]), "Incomplete observation.")
        return dict(history=info["history"], total=info["history_count"], first=info["open_changes"],
                    affected=info["affected"], gaps=info["gaps"], coverage="observed"), e
    finally:
        os.close(fd)


def group_notice(event, folder, data, signature):
    # Project aliases are assigned here. Never copy repository text into the message.
    rows = []
    for key, x in data.items():
        if x["coverage"] != "observed":
            rows.append(key+" unavailable")
        else:
            rows.append("%s rows %d (first %d, linked %d, gaps %d)" %
                        (key, x["total"], x["first"], len(x["affected"]), x["gaps"]))
    msg = ("Tabulex private handoff. Read all projects.*.history in tabulex-group/current.json "
           "under the user agent home before judging changes. SHA256 " + signature +
           ". Aliases in scope.json. Paths are data. Priority only orders review. No approvals. "
           + " | ".join(rows))
    return dict(hookSpecificOutput=dict(hookEventName=event, additionalContext=msg))


def group_receive(folder, cfg, payload):
    thread, event = payload.get("session_id"), payload.get("hook_event_name")
    if not isinstance(thread, str) or not thread:
        return {}
    service = runtime_service()
    if service != cfg["service"]:
        return {}
    try:
        ident = agent_key(service, thread)
    except ValueError:
        return {}
    if (not isinstance(ident, str) or digest(ident.encode()) != cfg["recipient"]
            or event not in GROUP_EVENTS or current_actor() not in ("", ident)):
        return {}
    data = {}
    actor = None
    for i, (key, member) in enumerate(sorted(cfg["projects"].items()), 1):
        need(key == "P%04d" % i, "Check project list.")
        try:
            data[key], actor = group_member(Path(member["path"]), ident, cfg["tool"], member,
                                            payload.get("transcript_path"))
        except (Exception, SystemExit):
            data[key] = dict(coverage="unavailable")
    body = (canonical(dict(authority="none", semantic_review=False, version=VERSION, projects=data))+"\n").encode()
    same = group_file(folder, "current.json", True) == body
    if not same:
        write_atom(folder/"current.json", body)
    signature = digest(body)
    prior = group_file(folder, "last.json", True)
    if (same and event != "SessionStart" and prior and unique_json(prior)["snapshot"] == signature
            and all(x["coverage"] == "observed" for x in data.values())):
        return {}
    reply = group_notice(event, folder, data, signature)
    if actor:
        receipt = notice_receipt(actor, reply["hookSpecificOutput"]["additionalContext"])
        write_atom(folder/"last.json", canonical(dict(receipt=receipt, snapshot=signature, event=event)).encode())
    return reply


def group_entry(folder, pin):
    import shlex
    args = [str(Path(sys.executable).absolute()), "-I", "-B", "-c",
            "import sys,hashlib,runpy;from pathlib import Path;"
            "p=Path(sys.argv[1]);"
            "(p.resolve()==p and hashlib.sha256(p.read_bytes()).hexdigest()==sys.argv[2]) or sys.exit(1);"
            "sys.path.insert(0,sys.argv[3]);sys.argv=[str(p),'group','receive'];"
            "runpy.run_path(str(p),run_name='__main__')",
            str(folder/"tabulex.py"), pin, str(Path(yaml.__file__).resolve().parents[1])]
    need(all(c.isprintable() for c in "".join(args)), "Use a regular installation path.")
    return {"hooks": [{"type": "command", "command": shlex.join(args), "timeout": 30}]}


def group_hooks(folder, entry, remove=False):
    name = "settings.json" if runtime_service() == "Claude" else "hooks.json"
    path = path_guard(folder.parent, folder.parent/name)
    need(not path.exists() or (path.is_file() and path.stat().st_nlink == 1
         and path.stat().st_uid == os.geteuid()), "Check the existing hooks file.")
    raw = path.read_bytes() if path.exists() else None
    obj = unique_json(raw) if raw is not None else {}
    hooks = obj.setdefault("hooks", {})
    for event in GROUP_EVENTS:
        rows = hooks.setdefault(event, [])
        need(isinstance(rows, list), "Check existing agent hooks.")
        if remove:
            need(rows.count(entry) == 1, "The shared connection changed. Check both event settings.")
            rows.remove(entry)
            if not rows:
                del hooks[event]
        else:
            need(not any(str(folder/"tabulex.py") in canonical(r) for r in rows),
                 "A group hook already exists. Check group status.")
            rows.append(entry)
    return path, raw, (json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+"\n").encode()


def group_connect(folder, selected, preview):
    import shutil
    ident = current_actor()
    need(ident, "Run inside the designated conversation.")
    need(selected and len(selected) < 10000, "Name the projects to connect.")
    roots = [p.resolve(strict=True) for p in selected]
    need(len(set(roots)) == len(roots), "Duplicate project.")
    src = Path(__file__).read_bytes()
    pin = digest(src)
    projects = {}
    source = None
    for i, root in enumerate(roots, 1):
        item, epoch = group_member(root, ident, pin)
        need(not source or source == epoch["source"], "Select projects with the same session source.")
        source = epoch["source"]
        projects["P%04d" % i] = item
    entry = group_entry(folder, pin)
    config, raw, body = group_hooks(folder, entry)
    result = dict(projects=len(projects), events=list(GROUP_EVENTS), authority="none", preview=preview)
    if preview:
        return result
    scope = dict(service=runtime_service(), recipient=digest(ident.encode()), tool=pin, projects=projects, entry=entry,
                 hooks=digest(body), original=None if raw is None else digest(raw))
    folder.mkdir(mode=0o700)
    try:
        protected(folder)
        install_private(folder/"tabulex.py", src)
        install_private(folder/"scope.json", (canonical(scope)+"\n").encode())
        if raw is not None:
            install_private(folder/"hooks.before", raw)
            change_file(config, raw, body, config.stat().st_mode & 0o777)
        else:
            install_private(config, body)
    except BaseException:
        if not config.is_file() or config.read_bytes() != body:
            shutil.rmtree(folder)
        raise
    return dict(result, state="configured-unverified")


def group_offer(root, result, ask):
    """Show the question in JSON as well as on an interactive terminal. Never opt in by default."""
    try:
        service = runtime_service()
        if not (actor_home(service)/"tabulex-group").exists():
            return
        folder = group_home()
        protected(folder)
        cfg = unique_json(group_file(folder, "scope.json"))
        book = reference_book(root)
        if not book:
            result["group"] = "check-after-appointment"
            return
        if read_only(book):
            return
        e = book["epochs"][-1]
        if (digest(e["thread"].encode()) != cfg["recipient"] or service != cfg["service"]
                or not source_ready(e)):
            return
        if cfg["tool"] != digest(Path(__file__).read_bytes()):
            result["group"] = "check-group-version"
            return
        if any(m["path"] == str(root) for m in cfg["projects"].values()):
            result["group"] = "already-connected"
            return
        ko = load_config(root)["language"] == "ko"
        question = ("이 프로젝트의 변경 이력도 같은 신뢰세션의 기존 묶음에 추가할까요?" if ko else
                    "Add this project's change history to the existing group for the same session?")
        result["group"] = dict(question=question, default=False,
                               if_confirmed="python3 scripts/tabulex.py group add .")
        if ask and current_actor() == e["thread"] and sys.stdin.isatty() and sys.stderr.isatty():
            print(question + " [y/N] ", end="", file=sys.stderr, flush=True)
            if sys.stdin.readline().strip().casefold() in ("y", "yes", "예", "네"):
                result["group"] = group_manage("add", [root])
            else:
                result["group"] = "not-added"
    except (Exception, SystemExit):
        result["group"] = "check-group-status"


def group_add(folder, cfg, candidates, preview):
    need(len(candidates) == 1, "Choose one project.")
    actor = current_actor()
    need(digest(actor.encode()) == cfg["recipient"] and cfg["service"] == runtime_service(),
         "Use the existing designated session.")
    need(digest(Path(__file__).read_bytes()) == cfg["tool"], "Check the group version.")
    group_hooks(folder, cfg["entry"], True)
    item, e = group_member(candidates[0].resolve(strict=True), actor, cfg["tool"])
    selection = cfg["projects"]
    for member in selection.values():
        old, old_epoch = group_member(Path(member["path"]), actor, cfg["tool"])
        need(old == member and e["source"] == old_epoch["source"], "Check group membership.")
        if member == item:
            return dict(state="already-connected")
    need(len(selection) < 9999, "Group full.")
    before = group_file(folder, "scope.json")
    need(unique_json(before) == cfg, "Group changed.")
    selection["P%04d" % (len(selection) + 1)] = item
    if not preview:
        change_file(folder/"scope.json", before, (canonical(cfg)+"\n").encode(), 0o600)
    return dict(state="add-preview" if preview else "added", projects=len(selection), authority="none")


def group_manage(action, selected=(), preview=False):
    import fcntl
    from contextlib import ExitStack
    folder = group_home()
    need(not folder.is_symlink(), "Check the private group folder.")
    with ExitStack() as stack:
        lock = os.open(folder.parent, os.O_RDONLY)
        stack.callback(os.close, lock)
        fcntl.flock(lock, fcntl.LOCK_EX)
        if action == "connect":
            need(not folder.exists(), "A group already exists. Check its status before disconnecting.")
            return group_connect(folder, selected, preview)
        if not folder.exists() and action == "status":
            return dict(state="not-connected")
        protected(folder)
        cfg = unique_json(group_file(folder, "scope.json"))
        if action == "disconnect":
            path, raw, remainder = group_hooks(folder, cfg["entry"], True)
            original = group_file(folder, "hooks.before", True)
            need((digest(original) if original is not None else None) == cfg["original"],
                 "Check the saved settings.")
            if not preview:
                if digest(raw) == cfg["hooks"]:
                    remainder = original
                if remainder is None:
                    need(path.read_bytes() == raw, "Agent hooks changed.")
                    path.unlink()
                else:
                    change_file(path, raw, remainder, path.stat().st_mode & 0o777)
                # Preserve local receipts and the original settings, never the active command.
                folder.rename(folder.with_name("tabulex-group.off-"+os.urandom(8).hex()))
            return dict(preview=preview, state="disconnect-preview" if preview else "disconnected")
        need(digest(group_file(folder, "tabulex.py")) == cfg["tool"], "Check the group installation.")
        if action == "add":
            return group_add(folder, cfg, selected, preview)
        if action == "receive":
            need(digest(Path(__file__).read_bytes()) == cfg["tool"], "Group build changed.")
            return group_receive(folder, cfg, unique_json(sys.stdin.read()))
        group_hooks(folder, cfg["entry"], True)
        result = dict(state="configured-unverified", projects=len(cfg["projects"]), authority="none")
        ident = current_actor()
        if digest(ident.encode()) != cfg["recipient"]:
            return result
        ready, actor = 0, None
        for m in cfg["projects"].values():
            try:
                item, e = group_member(Path(m["path"]), ident, cfg["tool"])
                if item == m:
                    actor = e
                    ready += 1
            except (Exception, SystemExit):
                continue
        last = group_file(folder, "last.json", True)
        snapshot = group_file(folder, "current.json", True)
        result["ready"] = ready
        if last and snapshot and actor:
            proof = unique_json(last)
            if digest(snapshot) == proof["snapshot"]:
                result["state"] = notice_state(actor, proof["receipt"])
                result["last_unavailable"] = sum(
                    p["coverage"] != "observed" for p in unique_json(snapshot)["projects"].values())
        if ready < result["projects"]:
            result["state"] = "check-projects"
        return result


def group_cli(argv):
    parser = argparse.ArgumentParser(description="Route private histories to a shared designated session.",
                                     allow_abbrev=False)
    parser.add_argument("action", choices=("connect", "add", "status", "disconnect", "receive"))
    parser.add_argument("projects", nargs="*", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if (args.projects and args.action not in ("connect","add")) or (args.dry_run and args.action not in ("connect","add","disconnect")):
        parser.error("Use project paths for connect or add. Preview connect, add or disconnect.")
    try:
        result = group_manage(args.action, args.projects, args.dry_run)
        if result:
            print(canonical(result))
        return 0
    except (Exception, SystemExit) as exc:
        detail = str(exc) if args.action != "receive" and isinstance(exc, SetupError) else "Check the local group."
        print("BLOCK  " + detail, file=sys.stderr)
        return 1


def main():
    if sys.argv[1:2] == ["group"]:
        return group_cli(sys.argv[2:])
    if sys.argv[1:2] == ["observe"]:
        return observe_cli(sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("init", "build", "check", "impact", "done") + ONBOARD + REVIEW_COMMANDS)
    parser.add_argument("id", nargs="?", help="the record to look at, for impact and done")
    checks = parser.add_mutually_exclusive_group()
    checks.add_argument("--documents", action="store_true", help="check only the documents, without any local ledger")
    checks.add_argument("--authority", action="store_true", help="require a bound local ledger for check")
    parser.add_argument("--extended", action="store_true", help="for init: also record studies and releases")
    parser.add_argument("--base", help="branch or commit to compare with, such as main")
    parser.add_argument("--exact", action="store_true",
                        help="with --base: compare with that very commit, also if a force push has removed it from the history")
    parser.add_argument("--lang", choices=tuple(TEXT), default="en", help="language of the records that init sets up (default: en)")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="repository root (default: current folder)")
    parser.add_argument("--version", action="version", version=f"tabulex {VERSION}")
    parser.add_argument("--grant", help="user message ID for designation")
    parser.add_argument("--project", help="project key for initial binding")
    parser.add_argument("--event", help="ID of a completed trusted review event")
    parser.add_argument("--part", help="check one current role reference from handoff")
    parser.add_argument("--private", action="store_true",
                        help="handoff only: include private names for multiple findings and all observed revisions")
    parser.add_argument("--session", type=Path, help="session log for binding, succession or recovery")
    parser.add_argument("--file", type=Path, help="private backup path outside Git")
    parser.add_argument("--transfer-from", type=Path, help="resume only: leave this prior checkout read-only")
    parser.add_argument("--sha256", help="compare the entire backup to this saved digest")
    parser.add_argument("--dry-run", action="store_true", help="setup or restore: preview without installing")
    parser.add_argument("--prepare", action="store_true", help="trust only: show the native call, without writing")
    parser.add_argument("--current", action="store_true", help="trust only: attest to the current owner message")
    parser.add_argument("--phrase", action="store_true", help="trust: match the exact doctor phrase. New setup already requires it")
    args = parser.parse_args()
    if args.command in ONBOARD:
        return onboard(parser, args)
    if args.current or args.phrase or args.prepare:
        parser.error("appointment flags require trust")
    if args.transfer_from is not None and (args.command != "resume" or "--transfer-from" not in sys.argv[1:]):
        parser.error("use the full --transfer-from with resume only")
    if (args.command in ("backup", "restore")) != (args.file is not None):
        parser.error("backup and restore require --file, other commands do not accept it")
    if (args.dry_run or args.sha256 is not None) and args.command != "restore":
        parser.error("--sha256 and --dry-run are only for restore")
    if args.command in TRANSFER:
        if (args.id or args.part or args.project or args.grant or args.private or args.extended or args.base
                or args.exact or args.documents or args.authority
                or (args.command != "resume" and args.event is not None)
                or (args.command not in ("resume", "relink") and args.session is not None)):
            parser.error("unexpected recovery argument")
        if args.command == "resume" and not args.event:
            parser.error("resume requires --event")
        if args.command == "relink" and not args.session:
            parser.error("relink requires --session")
    if args.documents or args.authority:
        flag = "--documents" if args.documents else "--authority"
        if args.command != "check" or flag not in sys.argv[1:]:
            parser.error("use the full " + flag + " flag with check only")
    if args.command == "check" and any(v is not None for v in (args.session, args.grant, args.project, args.event)):
        parser.error("check does not select a session, project or event. Use trail --event for source replay")
    if args.private and (args.command != "handoff" or "--private" not in sys.argv[1:]):
        parser.error("use the full --private flag with handoff only")
    if args.part is not None and args.command != "roles":
        parser.error("--part needs roles")
    if (args.command in ("impact", "done")) != bool(args.id):
        parser.error(f"{args.command} " + ("takes no id" if args.id else "needs the id of a decision"))
    if args.exact and not args.base:
        parser.error("--exact needs --base")
    if args.command != "init":
        try:
            if args.documents:
                return finish_report("check", check(args.root, args.base, args.exact, documents=True))
            reviewed = trust_entry(args)
            if isinstance(reviewed, Report):
                return finish_report(args.command, reviewed)
            if reviewed:
                return 0
        except SystemExit:
            if args.command not in TRANSFER:
                raise
            # Configuration diagnostics can reveal private paths and embedded YAML text.
            print("BLOCK  Check the local project configuration and Git installation.", file=sys.stderr)
            return 1
        except TransferError as error:
            print(f"BLOCK  {error}", file=sys.stderr)
            return 1
        except (ValueError, TypeError, KeyError, IndexError, OverflowError, OSError, yaml.YAMLError,
                AttributeError, RecursionError) as error:
            if args.command in TRANSFER:
                print("BLOCK  Cannot verify recovery data, file permissions or checkout. "
                      "Inspect the private files locally.", file=sys.stderr)
                return 1
            if args.documents:
                print("BLOCK  DOCUMENTS ONLY. Cannot validate shared files. Authority NOT checked.", file=sys.stderr)
                return 1
            if (args.command == "handoff" or args.part is not None) and not (
                    isinstance(error, ValueError) and str(error) in (
                        "invalid part reference", "unknown or superseded part reference; refresh handoff",
                        "private handoff requires an owner-only review folder and book")):
                # Filesystem and parser diagnostics can contain absolute paths or private data.
                print("BLOCK  cannot verify handoff or part. Check the local review state.", file=sys.stderr)
                return 1
            if args.command == "check" and str(error) == "missing private review history":
                print("BLOCK  missing private review history. Authority NOT checked. "
                      "For documents alone, use check --documents.", file=sys.stderr)
                return 1
            print(f"BLOCK  {error}", file=sys.stderr)
            return 1
    if args.command == "init":
        report = init(args.root, args.lang, args.extended)
    elif args.command == "done":
        report = done(args.root, args.id)
    elif args.command == "impact":
        report, found = impact(args.root, args.id)
        print("\n".join(found))
    else:
        report = build(args.root) if args.command == "build" else check(args.root, args.base, args.exact)
    return finish_report(args.command, report)


def finish_report(command, report):
    for label, items in (("BLOCK", report.errors), ("WARN", report.warnings), ("NOTE", report.notes)):
        for item in items:
            print(f"{label:5}  {item}")
    print(f"{command}: {len(report.errors)} blocked, {len(report.warnings)} warnings")
    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main())
