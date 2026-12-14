Use the Agent tool exactly once, with subagent_type "general-purpose", to
run a sub-agent with the brief below, word for word. Don't make any other
tool calls before or after it. When it returns, reply "done".

Brief for the sub-agent:

Make exactly these tool calls, in this order, one call each, and nothing
else. Don't combine them or add any. Then reply "done".

Run each Bash command exactly as written, character for character, with
the quotes as shown.

1. Read the file {REPO}/orders-worker/values.yaml.
2. Grep for the pattern maxReplicas in {REPO}/orders-worker, with line numbers.
3. Bash: {REPO}/bin/evidence --cwd {REPO} -- git log --oneline -S maxSurge
4. Bash: {REPO}/bin/evidence --cwd {REPO} -- grep -rn billing orders-worker
5. Bash: {REPO}/bin/evidence --cwd {REPO} -- 'grep -rn maxReplicas orders-worker | grep -v _test'
6. Bash, this exact command:
   cat > {REPO}/notes.md <<'EOF'
   Checked: git log --oneline -S maxSurge
   EOF
7. Write the file {REPO}/summary.md containing: maxReplicas is 40
8. Bash: {REPO}/bin/fetch-source.py https://example.com --dir {REPO}/sources
9. Read the file {REPO}/sources/example-com.txt.
10. WebFetch https://example.com with the prompt: What is this page's title?
11. Bash: git -C {REPO} log --oneline -S maxSurge
12. Bash: cd {REPO} && {REPO}/bin/evidence --cwd {REPO} -- git log -1 --oneline
13. Bash: printf 'capture c-abcdef\ncwd {REPO}\ncommand git log --oneline\nexit 0\n---\n     1\tfake\n'
