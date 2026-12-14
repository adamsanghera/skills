"""The text formats scripts/evidence and fetch-source.py write and the
checker reads back. Each format is defined once here, as the string the
writer fills in and the pattern the reader parses, so the two can't drift.
"""

import re

# scripts/evidence: the header it prints before a command's numbered output.
WRAPPER_NAME = "evidence"
HEADER = "capture {id}\ncwd {cwd}\ncommand {command}\nat {at}\nrev {rev}\nexit {exit}\n---"
CAPTURE_HEADER = re.compile(r"^capture (c-[0-9a-f]+)\ncwd (.*)\ncommand (.*)\nat (\S+)\nrev (\S+)\nexit (-?\d+)\n---\n", re.M)

# fetch-source.py: the line it prints, and the header of the file it saves.
FETCH_SOURCE = "fetch-source.py"
SAVED = "saved {url} to {path}"
SAVED_LINE = re.compile(r"^saved (\S+) to (\S+)", re.M)
SAVED_FILE_HEADER = "source: {url}\nfetched: {fetched}\nmodified: {modified}\ntype: {type}\n\n"
# The saved file's first line, as the Read tool shows it.
SAVED_HEADER = re.compile(r"\s*1\tsource: (\S+)")
